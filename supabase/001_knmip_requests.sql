-- KNMIP 코드북 등록 신청 접수함. 정본은 GitHub 저장소이고, 여기에는 신청과 처리 상태만 둔다.
-- 여러 서비스가 함께 쓰는 DB 라서: 이름은 모두 knmip_ 로 시작하고, 다른 표는 건드리지 않는다.
-- 되돌리기: 맨 아래 주석의 drop 문.
--
-- 접근: 표는 공개 키로 읽지도 쓰지도 못한다(RLS 켬 · 정책 없음). 신청은 함수 knmip_submit 로만 들어오고,
--       신청자는 접수 번호로 자기 신청의 상태만 본다(knmip_status). 관리자는 서버 키로 처리한다(명령 knmip inbox).

create table if not exists public.knmip_requests (
  id          uuid primary key default gen_random_uuid(),     -- 접수 번호 (추측할 수 없는 값)
  created_at  timestamptz not null default now(),
  site        text not null,                                   -- 병원 이름
  contact     text,                                            -- 담당자 연락처
  based_on    text,                                            -- 신청이 기준으로 삼은 코드북 판본
  payload     jsonb not null,                                  -- 신청 파일(knmip-request/1) — 환자 정보 없음
  status      text not null default 'received'
              check (status in ('received', 'approved', 'rejected', 'merged')),
  review      jsonb,                                           -- 관리자가 돌린 검사 결과
  note        text,                                            -- 신청자에게 보이는 처리 메모
  decided_at  timestamptz,
  released_in text                                             -- 반영된 판본
);

alter table public.knmip_requests enable row level security;   -- 정책 없음 = 공개 키·로그인 사용자 접근 0
revoke all on public.knmip_requests from anon, authenticated;
grant select, insert, update, delete on public.knmip_requests to service_role;

-- 신청 넣기: 형식과 크기만 본다(규칙 검사는 신청 전에 화면·nmdose 가, 승인 전에 관리자가 다시 한다).
create or replace function public.knmip_submit(request jsonb)
returns uuid
language plpgsql security definer set search_path = public
as $$
declare new_id uuid;
begin
  if request is null or jsonb_typeof(request) <> 'object' or request->>'format' <> 'knmip-request/1' then
    raise exception '신청 파일 형식이 아닙니다 (knmip-request/1)';
  end if;
  if coalesce(trim(request->>'site'), '') = '' or length(request->>'site') > 100 then
    raise exception '병원 이름(site)이 없거나 너무 깁니다';
  end if;
  if length(coalesce(request->>'contact', '')) > 200 then
    raise exception '연락처가 너무 깁니다';
  end if;
  if octet_length(request::text) > 200000 then
    raise exception '신청 파일이 너무 큽니다';
  end if;
  if jsonb_typeof(coalesce(request->'attributes', '[]'::jsonb)) <> 'array'
     or jsonb_typeof(coalesce(request->'entries', '[]'::jsonb)) <> 'array'
     or jsonb_array_length(coalesce(request->'attributes', '[]'::jsonb))
        + jsonb_array_length(coalesce(request->'entries', '[]'::jsonb)) = 0 then
    raise exception '신청할 방사성의약품·검사명이 없습니다';
  end if;
  if (select count(*) from knmip_requests where created_at > now() - interval '1 day') >= 50 then
    raise exception '오늘 접수 한도를 넘었습니다. 내일 다시 신청해 주세요';
  end if;
  insert into knmip_requests (site, contact, based_on, payload)
  values (trim(request->>'site'), nullif(trim(coalesce(request->>'contact', '')), ''), request->>'based_on', request)
  returning id into new_id;
  return new_id;
end $$;

-- 신청 상태 보기: 접수 번호를 아는 사람만.
create or replace function public.knmip_status(receipt uuid)
returns table (created_at timestamptz, site text, status text, note text, released_in text)
language sql security definer set search_path = public stable
as $$
  select r.created_at, r.site, r.status, r.note, r.released_in from knmip_requests r where r.id = receipt
$$;

revoke all on function public.knmip_submit(jsonb) from public;
revoke all on function public.knmip_status(uuid) from public;
grant execute on function public.knmip_submit(jsonb) to anon, authenticated, service_role;
grant execute on function public.knmip_status(uuid) to anon, authenticated, service_role;

-- 되돌리기:
--   drop function if exists public.knmip_status(uuid);
--   drop function if exists public.knmip_submit(jsonb);
--   drop table if exists public.knmip_requests;
