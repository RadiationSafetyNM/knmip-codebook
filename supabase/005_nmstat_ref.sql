-- 핵의학 통계의 대조 자료(회원 전용) — 대한핵의학회 전국 통계의 치료 건수처럼, 공개 저장소에 둘 수 없는 참고 값을 둔다.
-- 표는 잠그고(RLS·권한 없음), 회원은 nmstat_data(token) 의 'ref' 로만 받는다. 올리기는 nmstat_load 와 같은 올리기 토큰으로.
-- 값은 이 파일에 적지 않는다 — 비공개 저장소 ksnm-stats 의 scripts/ksnm_therapy.py --upload 가 올린다.
-- 되돌리기: 맨 아래 주석.

create table if not exists public.nmstat_ref (
  key        text primary key,              -- 예: ksnm_therapy
  data       jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.nmstat_ref enable row level security;
revoke all on public.nmstat_ref from anon, authenticated;
grant select, insert, update, delete on public.nmstat_ref to service_role;

-- 올리기: 한 열쇠의 자료를 통째로 바꾼다.
create or replace function public.nmstat_ref_load(upload_token text, ref_key text, data jsonb)
returns jsonb
language plpgsql security definer set search_path = public
as $$
begin
  if not exists (select 1 from nmstat_upload_keys k where k.token_hash = knmip_hash(coalesce(upload_token, ''))) then
    raise exception '올리기 토큰이 맞지 않습니다';
  end if;
  if ref_key !~ '^[a-z0-9_]{1,40}$' or jsonb_typeof(data) <> 'object' or length(data::text) > 200000 then
    raise exception '자료 형식이나 크기가 맞지 않습니다';
  end if;
  insert into nmstat_ref (key, data, updated_at) values (ref_key, data, now())
  on conflict (key) do update set data = excluded.data, updated_at = now();
  return jsonb_build_object('key', ref_key, 'bytes', length(data::text));
end $$;

revoke all on function public.nmstat_ref_load(text, text, jsonb) from public;
grant execute on function public.nmstat_ref_load(text, text, jsonb) to anon, authenticated, service_role;

-- 회원 전용 조회에 'ref' 를 더한다(003 의 함수를 바꿔 넣음 — 나머지는 그대로).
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
                        from nmstat_counts n), '[]'::jsonb),
    'ref', coalesce((select jsonb_object_agg(r.key, r.data) from nmstat_ref r), '{}'::jsonb));
end $$;

-- 되돌리기:
--   003_nmstat.sql 의 nmstat_data 정의를 다시 실행한 뒤
--   drop function if exists public.nmstat_ref_load(text, text, jsonb);
--   drop table if exists public.nmstat_ref;
