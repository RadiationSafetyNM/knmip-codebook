-- 핵의학 통계 올리기 전용 함수 — GitHub 예약 실행(월 1회)이 공유 DB 의 서버 키 없이 통계 표만 고칠 수 있게 한다.
-- 올리기 토큰(무작위)의 해시만 DB 에 둔다. 토큰이 새어 나가도 할 수 있는 일 = 통계 표(nmstat_*) 덮어쓰기뿐
-- — 다시 수집하면 원상 복구, 토큰은 해시 줄을 지우고 새로 넣으면 바뀐다. 회원·lawbot·CarVoice 표에는 닿지 않는다.
-- 되돌리기: 맨 아래 주석.

create table if not exists public.nmstat_upload_keys (
  token_hash text primary key,              -- sha256(토큰) — 원문은 저장하지 않는다
  label      text not null,
  created_at timestamptz not null default now()
);
alter table public.nmstat_upload_keys enable row level security;
revoke all on public.nmstat_upload_keys from anon, authenticated;
grant select, insert, update, delete on public.nmstat_upload_keys to service_role;

-- 올리기: codes 는 덧붙이거나 고치고, counts 는 들어온 연도만 지우고 새로 넣는다(과거 연도는 그대로).
create or replace function public.nmstat_load(upload_token text, codes jsonb, counts jsonb, meta jsonb)
returns jsonb
language plpgsql security definer set search_path = public
as $$
declare yrs int[]; n int;
begin
  if not exists (select 1 from nmstat_upload_keys k where k.token_hash = knmip_hash(coalesce(upload_token, ''))) then
    raise exception '올리기 토큰이 맞지 않습니다';
  end if;
  if jsonb_typeof(codes) <> 'array' or jsonb_typeof(counts) <> 'array'
     or jsonb_array_length(codes) > 2000 or jsonb_array_length(counts) > 50000 then
    raise exception '자료 형식이나 크기가 맞지 않습니다';
  end if;
  insert into nmstat_codes (st5_cd, name, div_no, category, grp, in_codebook, knmip_ids)
  select c.st5_cd, c.name, c.div_no, c.category, c.grp, coalesce(c.in_codebook, false), coalesce(c.knmip_ids, '{}')
    from jsonb_to_recordset(codes) as c(st5_cd text, name text, div_no text, category text, grp text,
                                         in_codebook boolean, knmip_ids text[])
  on conflict (st5_cd) do update set name = excluded.name, div_no = excluded.div_no, category = excluded.category,
     grp = excluded.grp, in_codebook = excluded.in_codebook, knmip_ids = excluded.knmip_ids;
  select array_agg(distinct (x->>1)::int) into yrs from jsonb_array_elements(counts) x;
  delete from nmstat_counts where year = any(coalesce(yrs, '{}'));
  insert into nmstat_counts (st5_cd, year, inst_type, patients, uses, amount_k)
  select x->>0, (x->>1)::int, x->>2, (x->>3)::bigint, (x->>4)::bigint, (x->>5)::bigint
    from jsonb_array_elements(counts) x;
  get diagnostics n = row_count;
  insert into nmstat_meta (id, updated_at, source, years, note)
  values (1, now(), coalesce(meta->>'source', ''), (select min(year) || '-' || max(year) from nmstat_counts), meta->>'note')
  on conflict (id) do update set updated_at = now(), source = excluded.source, years = excluded.years, note = excluded.note;
  return jsonb_build_object('years', yrs, 'counts', n);
end $$;

revoke all on function public.nmstat_load(text, jsonb, jsonb, jsonb) from public;
grant execute on function public.nmstat_load(text, jsonb, jsonb, jsonb) to anon, authenticated, service_role;

-- 올리기 토큰 등록(해시만): 아래 한 줄은 토큰을 만든 사람이 해시를 넣어 따로 실행한다.
--   insert into public.nmstat_upload_keys (token_hash, label) values ('<sha256 해시>', 'github-actions 월 1회 수집');
-- 되돌리기:
--   drop function if exists public.nmstat_load(text, jsonb, jsonb, jsonb);
--   drop table if exists public.nmstat_upload_keys;
