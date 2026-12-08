-- 점검용(읽기만 함): 이 DB 의 표마다 접근 규칙(RLS)이 켜져 있는지, 공개 키(anon)로 무엇을 할 수 있는지.
-- Supabase 콘솔 → SQL Editor 에 붙여 실행한다. 아무것도 바꾸지 않는다.

-- 1) 표: RLS 가 꺼진 표가 있으면 공개 키로 전부 읽고 쓸 수 있다 (rls = false 인 줄이 없어야 함)
select c.relname as table_name, c.relrowsecurity as rls,
       (select count(*) from pg_policies p where p.schemaname = 'public' and p.tablename = c.relname) as policies,
       has_table_privilege('anon', c.oid, 'select') as anon_select,
       has_table_privilege('anon', c.oid, 'insert') as anon_insert
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
order by 1;

-- 2) 정책: 누구에게 무엇을 허용하는지
select tablename, policyname, roles, cmd, qual, with_check
from pg_policies where schemaname = 'public' order by 1, 2;

-- 3) 함수: 공개 키로 실행할 수 있는 함수 (security definer 인데 anon 이 실행할 수 있으면 내용을 확인)
select p.proname as function_name, p.prosecdef as security_definer,
       has_function_privilege('anon', p.oid, 'execute') as anon_execute
from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public' order by 1;
