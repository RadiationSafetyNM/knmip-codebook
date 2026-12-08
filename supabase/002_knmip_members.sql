-- KNMIP 회원(신청 자격) — 아이디·비밀번호만, 실명·이메일 없음. 관리자는 메일로 받은 승인 요청을 보고 승인하되
-- 메일의 개인정보는 기록하지 않는다(퇴출자 메일 주소만 해시로 — 재가입 알아보기용).
--
-- Supabase 로그인 기능(auth)을 쓰지 않는다: 이 DB 를 lawbot·CarVoice 와 함께 쓰므로 프로젝트 전체의 가입 설정을
-- 바꾸지 않기 위해서다. 회원·세션은 knmip_ 표에만 있고, 공개 키로는 아래 함수만 부를 수 있다. 표는 모두 잠김.
-- 같은 체계를 핵의학 통계 사이트에서도 쓸 수 있도록 순수 SQL 로만 만든다(다른 DB 로 옮기기 쉬움).
--
-- 지키는 것
--  · 비밀번호·복구 코드·세션 토큰은 해시로만 저장(bcrypt / sha256). 복구 코드는 가입 때 한 번만 보여 준다.
--  · 로그인·복구 5번 실패하면 15분 잠금. 가입은 시간당 30건, 승인 대기는 30일 지나면 지운다.
--  · 신청은 승인된 회원만, 회원당 하루 5건. 신청 기록에 아이디가 남아 문제가 생기면 그 아이디를 퇴출한다.
-- 되돌리기: 맨 아래 주석.

create extension if not exists pgcrypto with schema extensions;

create table if not exists public.knmip_members (
  username      text primary key check (username ~ '^[a-z0-9_-]{3,20}$'),
  pw_hash       text not null,
  recovery_hash text not null,
  status        text not null default 'pending' check (status in ('pending', 'active', 'banned')),
  created_at    timestamptz not null default now(),
  approved_at   timestamptz,
  banned_at     timestamptz,
  ban_reason    text,
  failed        int not null default 0,
  locked_until  timestamptz,
  last_login    timestamptz
);
create table if not exists public.knmip_sessions (
  token_hash  text primary key,
  username    text not null references public.knmip_members(username) on delete cascade,
  expires_at  timestamptz not null
);
create table if not exists public.knmip_banned_emails (
  email_hash  text primary key,           -- sha256(소문자 메일 주소) — 원래 주소는 남기지 않는다
  created_at  timestamptz not null default now()
);
alter table public.knmip_requests add column if not exists submitter text;

alter table public.knmip_members enable row level security;
alter table public.knmip_sessions enable row level security;
alter table public.knmip_banned_emails enable row level security;
revoke all on public.knmip_members, public.knmip_sessions, public.knmip_banned_emails from anon, authenticated;
grant select, insert, update, delete on public.knmip_members, public.knmip_sessions, public.knmip_banned_emails to service_role;

-- ── 안쪽에서만 쓰는 함수 ────────────────────────────────────────────────────────────────
create or replace function public.knmip_hash(t text) returns text
language sql immutable set search_path = public, extensions
as $$ select encode(extensions.digest(t, 'sha256'), 'hex') $$;

create or replace function public.knmip_session_user(token text) returns public.knmip_members
language plpgsql security definer set search_path = public, extensions
as $$
declare m knmip_members;
begin
  select k.* into m from knmip_sessions s join knmip_members k on k.username = s.username
   where s.token_hash = knmip_hash(coalesce(token, '')) and s.expires_at > now();
  if m.username is null then raise exception '로그인이 필요합니다 (세션이 끝났습니다)'; end if;
  if m.status = 'banned' then raise exception '이용이 정지된 아이디입니다'; end if;
  return m;
end $$;

create or replace function public.knmip_check_lock(u text) returns void
language plpgsql security definer set search_path = public
as $$
begin
  if exists (select 1 from knmip_members where username = u and locked_until > now()) then
    raise exception '여러 번 틀려 잠시 잠겼습니다. 15분 뒤에 다시 해 주세요';
  end if;
end $$;

create or replace function public.knmip_fail(u text) returns void
language plpgsql security definer set search_path = public
as $$
begin
  -- 5번째 실패에서 15분 잠그고, 잠금이 풀린 뒤에는 다시 0부터 센다
  update knmip_members k
     set failed = case when k.locked_until is not null and k.locked_until <= now() then 1 else k.failed + 1 end,
         locked_until = case when (case when k.locked_until is not null and k.locked_until <= now() then 1 else k.failed + 1 end) >= 5
                             then now() + interval '15 minutes'
                             when k.locked_until <= now() then null else k.locked_until end
   where k.username = u;
end $$;

create or replace function public.knmip_new_recovery() returns text
language sql volatile set search_path = public, extensions
as $$ select upper(substr(h, 1, 4) || '-' || substr(h, 5, 4) || '-' || substr(h, 9, 4) || '-' || substr(h, 13, 4) || '-' || substr(h, 17, 4))
      from (select encode(extensions.gen_random_bytes(10), 'hex') as h) x $$;

-- ── 공개 키로 부르는 함수 ───────────────────────────────────────────────────────────────
-- 가입 → 복구 코드(한 번만 보여 줌). 상태는 승인 대기.
create or replace function public.knmip_signup(username text, password text) returns text
language plpgsql security definer set search_path = public, extensions
as $$
declare u text := lower(trim(coalesce(username, ''))); code text;
begin
  delete from knmip_members where status = 'pending' and created_at < now() - interval '30 days';
  if u !~ '^[a-z0-9_-]{3,20}$' then raise exception '아이디는 영문 소문자·숫자·_·- 로 3~20자입니다'; end if;
  if length(coalesce(password, '')) < 10 then raise exception '비밀번호는 10자 이상입니다'; end if;
  if lower(password) like '%' || u || '%' then raise exception '비밀번호에 아이디를 넣지 마세요'; end if;
  if exists (select 1 from knmip_members m where m.username = u) then raise exception '이미 쓰이는 아이디입니다'; end if;
  if (select count(*) from knmip_members where created_at > now() - interval '1 hour') >= 30 then
    raise exception '가입이 몰리고 있습니다. 잠시 뒤에 다시 해 주세요';
  end if;
  code := knmip_new_recovery();
  insert into knmip_members (username, pw_hash, recovery_hash)
  values (u, extensions.crypt(password, extensions.gen_salt('bf', 10)), extensions.crypt(code, extensions.gen_salt('bf', 10)));
  return code;
end $$;

-- 로그인 → 세션 토큰(12시간). 승인 대기도 로그인은 된다(상태 확인용) — 신청은 승인 뒤.
-- 틀렸을 때는 오류를 던지지 않고 error 칸으로 돌려준다 — 던지면 실패 횟수 기록까지 되돌려져 잠금이 안 걸린다.
create or replace function public.knmip_login(username text, password text)
returns table (token text, status text, expires_at timestamptz, error text)
language plpgsql security definer set search_path = public, extensions
as $$
declare u text := lower(trim(coalesce(username, ''))); m knmip_members; t text;
begin
  perform knmip_check_lock(u);
  select * into m from knmip_members k where k.username = u;
  if m.username is null or m.pw_hash <> extensions.crypt(coalesce(password, ''), m.pw_hash) then
    perform knmip_fail(u);
    return query select null::text, null::text, null::timestamptz, '아이디 또는 비밀번호가 맞지 않습니다'::text;
    return;
  end if;
  if m.status = 'banned' then raise exception '이용이 정지된 아이디입니다'; end if;
  update knmip_members set failed = 0, locked_until = null, last_login = now() where knmip_members.username = u;
  delete from knmip_sessions s where s.expires_at < now();
  t := encode(extensions.gen_random_bytes(32), 'hex');
  insert into knmip_sessions values (knmip_hash(t), u, now() + interval '12 hours');
  return query select t, m.status, now() + interval '12 hours', null::text;
end $$;

create or replace function public.knmip_logout(token text) returns void
language sql security definer set search_path = public
as $$ delete from knmip_sessions where token_hash = knmip_hash(coalesce(token, '')) $$;

create or replace function public.knmip_me(token text) returns table (username text, status text, created_at timestamptz)
language plpgsql security definer set search_path = public
as $$
declare m knmip_members := knmip_session_user(token);
begin
  return query select m.username, m.status, m.created_at;
end $$;

-- 복구 코드로 비밀번호 다시 정하기 → 새 복구 코드(옛 코드는 더 못 씀). 관리자는 끼지 않는다.
-- 틀렸을 때는 로그인과 같은 이유로 error 칸으로 돌려준다.
create or replace function public.knmip_recover(username text, recovery_code text, new_password text)
returns table (recovery text, error text)
language plpgsql security definer set search_path = public, extensions
as $$
declare u text := lower(trim(coalesce(username, ''))); m knmip_members; code text;
begin
  perform knmip_check_lock(u);
  select * into m from knmip_members k where k.username = u;
  if m.username is null or m.recovery_hash <> extensions.crypt(upper(trim(coalesce(recovery_code, ''))), m.recovery_hash) then
    perform knmip_fail(u);
    return query select null::text, '아이디 또는 복구 코드가 맞지 않습니다'::text;
    return;
  end if;
  if length(coalesce(new_password, '')) < 10 then raise exception '비밀번호는 10자 이상입니다'; end if;
  code := knmip_new_recovery();
  update knmip_members set pw_hash = extensions.crypt(new_password, extensions.gen_salt('bf', 10)),
         recovery_hash = extensions.crypt(code, extensions.gen_salt('bf', 10)), failed = 0, locked_until = null
   where knmip_members.username = u;
  delete from knmip_sessions s where s.username = u;
  return query select code, null::text;
end $$;

-- 신청 넣기(승인된 회원만, 하루 5건)
drop function if exists public.knmip_submit(jsonb);
create or replace function public.knmip_submit(token text, request jsonb) returns uuid
language plpgsql security definer set search_path = public
as $$
declare m knmip_members := knmip_session_user(token); new_id uuid;
begin
  if m.status <> 'active' then raise exception '관리자 승인 뒤에 신청할 수 있습니다'; end if;
  if request is null or jsonb_typeof(request) <> 'object' or request->>'format' <> 'knmip-request/1' then
    raise exception '신청 파일 형식이 아닙니다 (knmip-request/1)';
  end if;
  if coalesce(trim(request->>'site'), '') = '' or length(request->>'site') > 100 then
    raise exception '병원 이름(site)이 없거나 너무 깁니다';
  end if;
  if octet_length(request::text) > 200000 then raise exception '신청 파일이 너무 큽니다'; end if;
  if jsonb_typeof(coalesce(request->'attributes', '[]'::jsonb)) <> 'array'
     or jsonb_typeof(coalesce(request->'entries', '[]'::jsonb)) <> 'array'
     or jsonb_array_length(coalesce(request->'attributes', '[]'::jsonb))
        + jsonb_array_length(coalesce(request->'entries', '[]'::jsonb)) = 0 then
    raise exception '신청할 방사성의약품·검사명이 없습니다';
  end if;
  if (select count(*) from knmip_requests r where r.submitter = m.username and r.created_at > now() - interval '1 day') >= 5 then
    raise exception '하루 신청 한도(5건)를 넘었습니다';
  end if;
  if (select count(*) from knmip_requests r where r.created_at > now() - interval '1 day') >= 50 then
    raise exception '오늘 접수 한도를 넘었습니다. 내일 다시 신청해 주세요';
  end if;
  insert into knmip_requests (site, contact, based_on, payload, submitter)
  values (trim(request->>'site'), null, request->>'based_on', request - 'contact', m.username)
  returning id into new_id;
  return new_id;
end $$;

-- 내 신청 목록
create or replace function public.knmip_my_requests(token text)
returns table (id uuid, created_at timestamptz, site text, status text, note text, released_in text)
language plpgsql security definer set search_path = public
as $$
declare m knmip_members := knmip_session_user(token);
begin
  return query select r.id, r.created_at, r.site, r.status, r.note, r.released_in
                 from knmip_requests r where r.submitter = m.username order by r.created_at desc;
end $$;

-- 권한: 안쪽 함수는 아무도 직접 못 부르고, 공개 함수만 공개 키로.
revoke all on function public.knmip_hash(text), public.knmip_session_user(text), public.knmip_check_lock(text),
  public.knmip_fail(text), public.knmip_new_recovery() from public, anon, authenticated;
revoke all on function public.knmip_signup(text, text), public.knmip_login(text, text), public.knmip_logout(text),
  public.knmip_me(text), public.knmip_recover(text, text, text), public.knmip_submit(text, jsonb),
  public.knmip_my_requests(text) from public;
grant execute on function public.knmip_signup(text, text), public.knmip_login(text, text), public.knmip_logout(text),
  public.knmip_me(text), public.knmip_recover(text, text, text), public.knmip_submit(text, jsonb),
  public.knmip_my_requests(text) to anon, authenticated, service_role;

-- 되돌리기:
--   drop function if exists public.knmip_my_requests(text), public.knmip_submit(text, jsonb), public.knmip_recover(text, text, text),
--     public.knmip_me(text), public.knmip_logout(text), public.knmip_login(text, text), public.knmip_signup(text, text),
--     public.knmip_new_recovery(), public.knmip_fail(text), public.knmip_check_lock(text), public.knmip_session_user(text), public.knmip_hash(text);
--   drop table if exists public.knmip_sessions, public.knmip_banned_emails, public.knmip_members;
--   alter table public.knmip_requests drop column if exists submitter;
