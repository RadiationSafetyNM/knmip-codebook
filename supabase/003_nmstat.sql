-- 핵의학 통계(심평원 진료행위 통계를 표준명칭·검사군으로 가공) — **승인된 회원만** 본다.
-- 원자료는 정부 공개 자료지만, 학회가 가공한 통계는 회원 전용 서비스(2026-12-08 Dr. Ben 결정).
-- 표는 모두 잠그고(RLS·권한 없음), 회원은 세션 토큰을 넘겨 nmstat_data 함수로만 받는다(KNMIP 회원 체계 그대로).
-- 표에 넣는 일은 관리자 PC 의 scripts/nmstat_build.py 가 서버 키로 한다.
-- 되돌리기: 맨 아래 주석.

create table if not exists public.nmstat_codes (
  st5_cd      text primary key,          -- 심평원 행위 코드 앞 5자리
  name        text not null,             -- 심평원 수가 이름
  div_no      text,                      -- 분류 번호(다301 …)
  category    text not null,             -- 핵의학 영상 | 골밀도(따로)
  grp         text not null,             -- 검사군(PET · 뼈 · 심장 …)
  in_codebook boolean not null default false,
  knmip_ids   text[] not null default '{}'   -- 이 코드에 대응하는 표준명칭 번호(코드북 EDI 기준)
);
create table if not exists public.nmstat_counts (
  st5_cd      text not null references public.nmstat_codes(st5_cd) on delete cascade,
  year        int  not null,
  inst_type   text not null,             -- 계 · 상급종합병원 · 종합병원 · 병원급 · 의원급 · 보건기관등
  patients    bigint,                    -- 환자 수
  uses        bigint,                    -- 총사용량(시행 횟수)
  amount_k    bigint,                    -- 진료금액(천 원)
  primary key (st5_cd, year, inst_type)
);
create table if not exists public.nmstat_meta (
  id          int primary key default 1 check (id = 1),
  updated_at  timestamptz not null,
  source      text not null,
  years       text not null,
  note        text
);

alter table public.nmstat_codes enable row level security;
alter table public.nmstat_counts enable row level security;
alter table public.nmstat_meta enable row level security;
revoke all on public.nmstat_codes, public.nmstat_counts, public.nmstat_meta from anon, authenticated;
grant select, insert, update, delete on public.nmstat_codes, public.nmstat_counts, public.nmstat_meta to service_role;

-- 회원 전용 조회: 승인된 회원(세션 토큰)에게 통계 전체를 한 번에(코드 약 120 × 연도 × 종별 — 작다).
create or replace function public.nmstat_data(token text) returns jsonb
language plpgsql security definer set search_path = public
as $$
declare m knmip_members := knmip_session_user(token);
begin
  if m.status <> 'active' then raise exception '관리자 승인 뒤에 볼 수 있습니다'; end if;
  return jsonb_build_object(
    'meta', (select to_jsonb(x) - 'id' from nmstat_meta x),
    'codes', coalesce((select jsonb_agg(to_jsonb(c) order by c.grp, c.st5_cd) from nmstat_codes c), '[]'::jsonb),
    'counts', coalesce((select jsonb_agg(jsonb_build_array(n.st5_cd, n.year, n.inst_type, n.patients, n.uses, n.amount_k))
                        from nmstat_counts n), '[]'::jsonb));
end $$;

revoke all on function public.nmstat_data(text) from public;
grant execute on function public.nmstat_data(text) to anon, authenticated, service_role;

-- 되돌리기:
--   drop function if exists public.nmstat_data(text);
--   drop table if exists public.nmstat_counts, public.nmstat_codes, public.nmstat_meta;
