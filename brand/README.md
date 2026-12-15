# brand.volar.co.kr (VOLAR 브랜드 사이트 · Journal 칼럼)

Cloudflare Pages 프로젝트 `volar-mall` (계정 978977ebf6c9161d2a827bbfaa12d9dc, 직접 업로드 방식) → https://brand.volar.co.kr
2026-12-13부터 원본은 이 폴더가 기준이다. (예전 원본: 대표님 PC 바탕화면 `volar-mall` 폴더)

## 구조
- `journal-src/YYYY-MM-DD-<slug>.md` 칼럼 원본(머리말: slug, title, description, category, date, image, image_alt, read, product_name, product_url, status). `status: published`이고 date가 오늘 이전인 글만 발행된다.
- `journal-src/_topics.md` 주제 목록. 쓴 주제는 `[x]`.
- `tools/build_journal.py` → `deploy/` 생성(칼럼 페이지, 칼럼 목록, 홈 카드 3개, sitemap.xml, llms.txt).
- `assets/photos/` 칼럼 대표 사진 원본(`journal-*`만 deploy로 복사됨). 그 밖의 사진은 `deploy/assets/photos/`에 이미 있음.
- `deploy-manifest.json` deploy 폴더 파일 목록(배포 때 브라우저가 이 목록대로 파일을 모아 zip을 만든다).

## 발행 순서
1. 글 작성 → `journal-src/`에 저장, `_topics.md`에 `[x]`.
2. `cd brand && python3 -I tools/build_journal.py`
3. manifest 갱신:
   `python3 -c "import os,json;r='deploy';json.dump(sorted(os.path.relpath(os.path.join(d,f),r).replace(os.sep,'/') for d,_,fs in os.walk(r) for f in fs),open('deploy-manifest.json','w'),indent=0)"`
4. git add brand/ → commit → push origin main (force 금지). 커밋 해시를 기억.
5. Chrome에서 https://dash.cloudflare.com/978977ebf6c9161d2a827bbfaa12d9dc/pages/view/volar-mall/deployments/new 를 열고, `tools/deploy_inject.js`의 내용을 그 탭에서 실행(맨 위 SHA를 4번 커밋 해시로 바꿔서). 화면에 "All files were successfully uploaded" 확인 → Production 선택된 상태로 "Save and deploy" 클릭 → "Success!" 확인.
6. 1~2분 뒤 https://brand.volar.co.kr/sitemap.xml 과 새 글 주소가 열리는지 확인.

## 유입 측정 (2026-12-15~)
- 방문 수: Cloudflare Web Analytics 사이트 `brand.volar.co.kr` (대시보드 → Analytics → Web analytics). 비콘은 빌드가 모든 배포 페이지에 자동으로 넣는다(`CF_BEACON`).
- 자사몰로 넘어간 방문: 빌드가 volar.co.kr 링크에 `utm_source=brand.volar.co.kr&utm_medium=referral&utm_campaign=<home|journal_list|journal_<slug>>`를 자동으로 붙인다. 원본 `index.html`은 건드리지 않고 `deploy/`에만 붙는다.
