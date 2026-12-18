-- 신청을 누가 승인·반려했는지 남긴다 (2026-12-18).
-- 값 = 관리자 메일 주소(관리자 PC 의 KNMIP_ADMIN_EMAILS 에 있는 사람). 이 표는 공개 키로 읽을 수 없고,
-- 신청자가 보는 knmip_status 는 이 칸을 돌려주지 않는다.
-- Supabase SQL Editor 에서 한 번 실행. 이 칸이 없어도 승인·반려는 되지만 처리한 사람이 남지 않는다.

alter table public.knmip_requests add column if not exists decided_by text;

-- 되돌리기:
--   alter table public.knmip_requests drop column if exists decided_by;
