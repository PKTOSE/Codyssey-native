# Canvas 공지와 과제 마감일

Python 3.9 이상이 필요합니다. 미션1 폴더에 `.venv`가 없으면 YAML을 읽는 데 필요한 패키지를 한 번 설치합니다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

`canvas.yaml`에서 `base_url`과 `token`의 따옴표 안을 채웁니다. 파일이 없으면 `canvas.example.yaml`을 `canvas.yaml`로 복사하세요. `canvas.yaml`과 `canvas.local.yaml`은 Git에서 제외합니다. `course_id`, `start_date`, `end_date`를 비우면 현재 학기의 활성 강의와 공지 조회 기간을 자동으로 선택합니다.

```sh
.venv/bin/python canvas_report.py
```

한 강의의 공지를 먼저 확인하거나 별도 설정 파일을 적용할 수 있습니다.

```sh
.venv/bin/python canvas_report.py --probe --course-id 123 --start-date 2026-09-01
.venv/bin/python canvas_report.py --config canvas.local.yaml
```

`--probe`가 표시하는 제목과 본문을 실제 강의 공지 화면과 대조하세요. 빈 응답이면 날짜와 화면의 게시일을 확인하세요. 401은 토큰, 403은 권한, 404 또는 HTML 응답은 주소를 확인합니다.

활성 강의 중 학기 또는 강의 기간이 오늘을 포함하는 강의를 선택합니다. 기간이 불완전한 강의는 제외하고 표시하므로 ID와 시작일을 직접 지정할 수 있습니다. 공지는 기본적으로 학기 시작일부터 오늘까지 조회합니다. `start_date`와 `end_date`는 한국시간 기준 `YYYY-MM-DD` 형식입니다. 과제는 선택한 강의에서 API가 보여 주는 게시된 과제를 모두 가져오며 마감일이 비어 있는 과제도 포함합니다. 기본 출력은 `output/canvas.md`입니다.

설정 우선순위는 CLI 옵션, YAML 값, 기존 `CANVAS_*` 환경변수, 기본값 순입니다. YAML에서 값을 비워 두면 해당 환경변수나 기본값을 사용합니다. 설정 파일과 보고서의 상대 경로는 실행한 폴더를 기준으로 해석합니다.

실행마다 `data/raw/<실행 ID>/`에 공지 응답 원본 페이지와 완료 상태·범위·건수가 담긴 manifest를 보관합니다. 수집이 실패한 실행은 미완료로 남습니다. 성공하면 `data/prepared/announcements.jsonl`과 Markdown을 갱신하고, 없는 경우에만 `data/eval/gold.csv` 빈 양식을 만듭니다. 자동 추출 결과를 보기 전에 `data/prepared/announcements.jsonl`의 원문 텍스트와 공지 ID를 보고 정답표를 직접 작성하세요. 과제가 없는 공지 ID는 별도로 기록합니다.

과제 표의 날짜와 제출 방법은 Canvas 과제 API의 필드입니다. 공지 본문이나 첨부파일에서 과제를 추론하거나 연장 공지를 적용하지 않습니다. 사용자별 과제 날짜는 API의 적용된 override를 따릅니다. 공지 원본과 보고서에 개인정보가 포함될 수 있으므로 외부 공유 전에 확인하세요. 학교 환경에서 실행하고 화면과 대조하기 전에는 실제 수집이 검증된 것이 아닙니다.
