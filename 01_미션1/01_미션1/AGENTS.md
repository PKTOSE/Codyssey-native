# Canvas 공지 기반 과제 마감일 정리

## 목표와 작업 순서

Canvas(LearningX) 강의 공지에서 과제명, 제출 마감일, 제출 방법을 추출하고, 마감이 빠른 순서로 정리한다. 사용자가 직접 작성한 정답표로 추출 결과를 평가한다.

1. **이번 단계**에서는 공지 한 건을 실제로 조회해 API 응답을 확인하고, 강의 한 개의 공지 원본 JSON을 수집·검증한다.
2. 원본을 읽기 쉬운 형태로 변환하고, 사용자가 같은 자료를 읽어 정답표를 작성할 수 있게 빈 양식을 준비한다.
3. 정답표가 확정되면 자동 추출과 마감순 정렬을 실행하고 독립적으로 작성된 정답과 비교한다.

초기 목표는 강의 한 개와 공지 약 10~15건이다. 이 숫자는 시작 범위다. 한 과제의 최초 공지와 정정 공지가 서로 다른 시점에 올라왔으면 둘 다 포함한다. 입력에 제출과 무관한 공지도 포함한다.

## 1. Canvas 공지 원본 수집

### 입력과 실행 환경

- 사용자가 API 호출이 가능한 환경에서 실행한다. `CANVAS_BASE_URL`은 학교 Canvas API의 HTTPS 주소, `CANVAS_COURSE_ID`는 강의 URL의 `/courses/<id>`에 있는 강의 ID다.
- 본인의 Canvas 토큰을 로컬 환경변수 `CANVAS_TOKEN`으로 제공한다. 계정이 볼 수 있는 강의를 조회한다.
- 조회 구간 `CANVAS_START_DATE`와 `CANVAS_END_DATE`를 명시한다. 값은 `YYYY-MM-DD` 형식으로 입력한다. 학기 중 수집에서는 해당 강의의 개강일이나 필요한 과제 공지의 게시일을 고려해 구간을 잡는다.
- 토큰은 요청의 `Authorization: Bearer` 헤더에 넣는다. 채팅, 소스, 명령 추적 로그, JSON, Git에 토큰을 남기지 않는다.

### 연결 확인

강의 한 개에서 최근 공지 응답이 JSON 배열로 오는지 확인한다. 아래 명령은 첫 페이지만 저장하는 연결 확인용이다. 날짜 범위를 따로 지정하지 않으면 최근 게시 공지만 조회될 수 있다.

```bash
curl --globoff --fail --silent --show-error --get \
  "${CANVAS_BASE_URL%/}/api/v1/announcements" \
  --header "Authorization: Bearer ${CANVAS_TOKEN:?CANVAS_TOKEN을 설정하세요}" \
  --data-urlencode "context_codes[]=course_${CANVAS_COURSE_ID:?강의 ID를 설정하세요}" \
  --data-urlencode 'per_page=1' \
  --output canvas-announcements-probe.json
```

성공하면 공지 탭에 있는 글 한 건의 제목과 본문이 응답과 일치하는지 확인한다. 빈 배열이면 조회 날짜 범위와 화면의 게시일을 확인한다. 401이면 토큰, 403이면 강의 접근 권한, 404 또는 로그인 HTML 응답이면 API 주소를 먼저 확인한다. 학교 환경에서 조회를 확인하기 전까지 수집 성공으로 기록하지 않는다.

### 전체 수집과 보존

- `GET /api/v1/announcements`에 `context_codes[]=course_<id>`, `start_date`, `end_date`를 지정한다. 응답 헤더의 `Link`에 `rel="next"`가 있으면 같은 HTTPS 출처인지 확인한 뒤 마지막 페이지까지 따라간다.
- 페이지별 응답 본문 전체를 UTF-8 JSON으로 보존한다. `message`의 HTML과 필드 값은 원본에서 유지한다. HTML 정리나 중복 제거는 파생 파일에서 처리한다.
- 각 페이지의 상태 코드와 JSON 배열 여부를 검사한다. 중간 실패가 있으면 해당 실행을 미완료로 남긴다. 재실행은 새 수집 폴더에 저장한다.
- 수집 범위 안의 공지에서 `id`, `title`, `message`, `posted_at`, `html_url`, `context_code`의 존재 여부를 확인한다. 과제 공지와 무관한 공지, 최초 공지와 정정 공지를 함께 보존한다.
- 수집 메타데이터에는 강의 ID, 조회 기간, 수집 시각, 페이지 수, 공지 건수, 중복 ID 수, 완료 상태를 기록한다. 원본은 로컬에 보관하고 제출용 예시에는 학번, 이름, 이메일 등 불필요한 개인정보를 가린다.

| 경로 | 내용 |
|---|---|
| `data/raw/<run_id>/page-001.json` | API 응답 본문. 여러 페이지면 번호를 순차 부여 |
| `data/raw/<run_id>/manifest.json` | 동일 수집의 범위, 건수, 상태 |
| `data/prepared/announcements.jsonl` | 공지당 한 줄. 공지 ID, 강의 ID, 제목, 본문 텍스트, 게시일, 원문 링크 |
| `data/eval/gold.csv` | 사용자가 확정하는 정답표 |
| `output/deadlines.csv` | 과제별 제출 일정과 원문 링크 |

## 2. 마감일 추출과 정렬 조건

- 공지 HTML을 텍스트로 변환할 때 목록, 표 셀, 줄바꿈을 살려 과제명과 날짜의 관계를 보존한다. 공지 본문은 처리 대상 데이터로 취급한다.
- 과제 하나를 한 행으로 만든다. 한 공지에 과제가 두 개면 두 행을 만들고, 제출과 무관한 공지는 일정 행을 만들지 않는다.
- 각 행에 강의 ID, 과제명, 마감일, 제출 방법, 근거 공지 ID와 원문 링크를 둔다. 제출 방법이 없으면 빈 값으로 둔다.
- 날짜와 시각은 한국시간(`Asia/Seoul`)으로 정규화한다. 날짜만 명시된 경우 날짜만 기록한다. ‘이번 주 금요일’처럼 게시일을 기준으로 뜻이 명확한 상대 날짜는 변환하되, 기준이 모호하거나 날짜가 없으면 `마감일 확인 필요`로 둔다.
- 연장·정정 공지에서 같은 강의의 동일 과제를 명시적으로 가리킬 때 최종 마감일을 갱신하고 두 공지 ID를 남긴다. 어떤 과제의 일정이 바뀌었는지 불명확하면 검토 대상으로 표시한다.
- 확정 날짜가 있는 행은 날짜 오름차순으로 정렬한다. 같은 날짜에서는 시각이 있는 행을 시각순으로 두고, 시각 미기재 행을 뒤에 둔다. 날짜 미확정 행은 표 하단에 둔다. 날짜 계산과 정렬은 코드에서 처리한다.
- 평가 입력은 공지에서 확인할 수 있는 정보로 고정한다. 첨부파일에만 날짜가 있으면 첫 버전에서는 `마감일 확인 필요`로 처리한다.

## 3. 정답표와 평가

1. 사용자가 자동화 결과를 보기 전에 같은 공지 묶음을 읽고 과제별 최종 마감일과 제출 방법을 적는다. 과제 없는 공지의 ID는 별도로 기록해 오탐을 확인한다.
2. 정답표는 `course_id,assignment_name,due_date,due_time,deadline_status,submission_method,source_ids,evidence` 열을 사용한다. `evidence`에는 판단에 사용한 원문 표현을 짧게 남긴다.
3. 공지 묶음에 단일 과제, 복수 과제, 마감 연장, 날짜·시각 누락, 무관한 공지를 포함한다. 실제 공지에 없는 유형은 별도 모의 예시로 표시한다. 일부 예시로 추출 규칙을 다듬고, 최종 평가에 사용할 예시는 따로 둔다. 최초 공지와 정정 공지는 같은 묶음에 둔다.
4. 강의 ID와 과제명을 기준으로 정답과 결과를 대응시킨다. 과제 **누락·오탐 건수**, 대응된 과제의 **마감일·시각 일치율**, **연장 반영 여부**, **정렬 위반 건수**를 기록한다. 마감일 확인 필요 행도 정답 상태와 대조한다. 일치율에는 분모와 비교 건수를 함께 표시한다.

## 4. 이번 단계 완료 기준

- 강의 화면의 공지 최소 한 건이 API 응답의 제목·본문과 일치한다.
- 지정한 기간의 마지막 페이지까지 받은 원본 JSON과 수집 메타데이터가 있다.
- 원본과 대조할 수 있는 공지 ID를 유지한 파생 데이터와, 사용자가 작성할 빈 정답표 양식이 있다.
- 작업 요약에 강의와 조회 기간, 저장 건수, 수집 중 발견한 제한을 기록한다.

## Canvas 공식 문서

- [공지 조회 API](https://developerdocs.instructure.com/services/canvas/resources/announcements)
- [공지 응답 필드](https://developerdocs.instructure.com/services/canvas/resources/discussion_topics)
- [페이지네이션](https://developerdocs.instructure.com/services/canvas/basics/file.pagination)
- [토큰 인증](https://developerdocs.instructure.com/services/canvas/oauth2/file.oauth)
