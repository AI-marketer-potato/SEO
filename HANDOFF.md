# 작업 핸드오프 (2026-05-25)

## 지금 해야 할 일 (다음 세션에서 이어서)
**"저번주(2026-05-18 ~ 05-24) '마케터' 포지션을 오픈한 모든 회사" 수집**

- 워크플로우 규칙은 `claude.md` → `search.md` 를 따른다 (browser use 스킬 사용).
- search.md 요지:
  1. 브라우저 자동화로 wanted / jobkorea / saramin 에서 **일주일 전 등록 공고** 검색
  2. 키워드: 이번엔 "퍼포먼스 마케터"가 아니라 **"마케터"**(더 넓게)
  3. `searchword.csv` 에 **append**, 날짜는 `YYYY-MM-DD`
  4. 각 회사 홈페이지 찾기 (채용페이지 우선 → 없으면 메인)
  5. 이메일 찾기 (career_email 우선 → 없으면 일반 email)
- 검증은 `validation.md` (대행사면 agency 열에 X).

### 주의: 날짜 필터
- Wanted 리스트 API(`/api/v4/jobs`)에는 **게시일이 없음**(due_time=마감일). job_sort=job.latest_order 로 최신순 정렬만 가능.
- "저번주 등록" 필터는 공고 상세 페이지나 브라우저 화면의 등록일 표기를 봐야 함.

## 현재 데이터 상태
- `searchword.csv` = 354건 (04-20 ~ 05-23, 퍼포먼스 마케터). **백업: `searchword.backup.2026-05-25.csv`**
- 컬럼: `site,date,company,title,posting_url,homepage,email,agency,career_email`

## 이번 세션에서 완료한 것
1. **git**: 초기 커밋 + push (origin/main, AI-marketer-potato/SEO)
2. **CSV 병합**: searchword.csv + searchword_new.csv → 354건 (posting_url 중복 0, 날짜 내림차순)
3. **메일 주제 변경** (`hitchhiker-ai.md`): "채용 공백 외주" → **"네이버 블로그 로직 변경 → 자체 블로그 필요"**.
   - 콜드 오픈, 가격 비움(상담 중심), CTA는 캘린들리 제거하고 **회신 유도**.
   - `mail.md` 제목도 변경: `[회사명] 네이버 블로그 로직이 바뀌었습니다 - 이제 자체 블로그가 필요한 이유`
4. **블로그 판별 스크립트** (`_blog_check.py`): homepage 크롤링해 자체 블로그/콘텐츠 운영 여부 판별 → `noblog.csv`.
   - 최신 실행 결과: own 209 제외, **noblog 145건** (none 64 / naver_only 8 / recruit_page 10 / no_homepage 46 / unreachable 17).
   - 확정 타깃(콘텐츠 없음 확실)은 none+naver_only = **72건**.
   - 미해결 질문: noblog 범위를 72건만 쓸지 145건 전체 쓸지 사용자 결정 대기 중이었음.

## 헬퍼 스크립트
- `_search_enrich.py`: 회사명 → DuckDuckGo 검색으로 홈페이지/이메일 보강 (※ 경로가 옛 폴더로 하드코딩됨: `jobkoreawantedsaramin/`. 현재 폴더 기준으로 고쳐야 함)
- `_merge.py`: _results.json 의 홈페이지를 CSV에 병합 (※ 동일하게 경로 하드코딩 문제)
- `_blog_check.py`: 블로그 판별 (경로 OK)
