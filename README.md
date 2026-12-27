# 📈 Stock Briefing — 내 종목 공시 AI 브리핑

보유 종목을 등록하면 **매일 아침 내 종목의 공시만 AI가 요약해 메일로** 보내주고,
웹에서는 공시에 대해 **질문하면 근거와 함께 답변**(RAG)하며,
🇰🇷🇺🇸🇯🇵 3개 시장 포트폴리오의 **최근 조회 시세 기준 수익률을 환율 환산**으로 보여주는 서비스.
서버 없이 GitHub Actions + Vercel 무료 티어로 동작하며 **월 유지비 0원**.

> 🛠 **[개발 여정 보기 (DEVLOG.md)](DEVLOG.md)** — 초기 개발과 이후 연동 변경·검증 범위의 기록
>
> 기획 배경과 로드맵은 [docs/PLAN.md](docs/PLAN.md), 설치는 [SETUP.md](SETUP.md),
> CI/CD와 Vercel 설정은 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 참고.

## 주요 기능

| 기능 | 설명 |
|---|---|
| 🌅 **아침 맞춤 브리핑** | 매일 07:30, 회원별로 자기 보유 종목의 신규 공시만 AI 요약해 메일 발송. 유상증자·합병 등 중요 공시는 제목에 ⚠️ 표시 |
| 💬 **공시 Q&A (RAG)** | "삼성전자 시설투자 얼마야?" → 벡터 검색으로 관련 공시 원문을 찾아 근거 링크와 함께 답변 |
| 📥 **온디맨드 수집** | DB에 없는 종목을 질문하면 그 자리에서 수집 버튼 → GitHub Actions가 최근 90일 공시를 인덱싱 → 완료 시 자동 재검색 |
| 💼 **3개 시장 포트폴리오** | 최근 시세·환율 조회, 계좌/증권사 필터, 통화 보기 저장. 일부 시세·환율 누락 시 합계와 추정 비중에 표시 |
| 📝 **직접 투자 매매 이력** | 실제 체결 내역을 기록해 직접 잔고·평단 갱신, 통화/증권사별 실현손익 집계. 실제 주문은 보내지 않음 |
| 📡 **공시·메일 상태** | 종목별 수집 완료/신규 없음/실패 구분, 최근 성공 시각과 본인 메일 전달 결과 확인 |
| 🔍 **종목 자동완성** | "skt", "삼전", "apple" 같은 입력도 정식 종목명·코드로 해석 |
| 👤 **회원 시스템** | 이메일 로그인(httpOnly 쿠키 세션), 닉네임, 알림 수신 토글. 보유 종목은 RLS로 본인만 접근 |
| 🔗 **Stock-Trading 연동** | 회원별 1회 표시 토큰으로 로컬 러너의 전체 잔고 스냅샷 동기화. 서버에는 SHA-256 해시만 저장 |
| 🕶️ **공개 범위 동의** | 기본 비동의. watchlist와 동의 회원의 종목명만 익명·중복 제거해 공개 브리핑에 포함 |

## 아키텍처

```
[배치 축 — GitHub Actions, 평일 07:30 KST]
  내부 수집: watchlist.yaml + 전 회원 보유 종목(Supabase)
      → dart.py / edgar.py / edinet.py (한·미·일 공시 목록·원문)
      → summarize.py (Gemini API 요약, 모델 설정은 아래 참고)
      → embed.py (Gemini 임베딩 → Supabase pgvector, RAG 인덱싱)
      → publish.py (공개 JSON은 watchlist + 공개 동의 종목만)
      → emailer.py + notify.py (회원별 맞춤 메일, 중요 공시 ⚠️)

[웹 축 — Next.js on Vercel]
  /            공시 Q&A: 질문 → 임베딩 → match_filings 벡터검색 → Gemini 답변+출처
  /portfolio   실제 투자: 실계좌 자산 · 직접/자동 보유종목 · 매매 이력 · 예상 세금
  /portfolio/paper 모의매매: 증권사별 통합 총자산 · 모의 보유종목 · 자동매매 성과
  /api/*       ask · auth · holdings · integration-token · sync/holdings · quotes 등
                └ collect는 workflow_dispatch로 배치 축의 수집을 원격 실행

[데이터 축 — Supabase]
  filings · holdings(RLS) · member_settings(RLS) · integration_tokens(서버 전용 해시) · Auth
```

### AI 모델과 실행 경계

| 용도 | 코드 기본값 | 설정 |
|---|---|---|
| 배치 공시 요약 | `gemini-2.5-flash` | `GEMINI_MODEL` |
| 웹 공시 Q&A | `gemini-2.5-flash-lite` | `GEMINI_ANSWER_MODEL` → `GEMINI_MODEL` → 기본값 순 |
| 공시·질문 임베딩 | `gemini-embedding-001` | `EMBEDDING_MODEL` |

위 값은 [배치 설정](pipeline/config.py)과 [웹 설정](web/src/lib/server/config.ts)의 기본값이며 운영 환경의 선택값을 공개한 것이 아닙니다. Stock-Trading의 Discord 대화·시장 브리핑·SEPA는 별도 AI 실행 경로입니다. 그쪽 AGY/Codex 모델을 변경해도 이 저장소의 Gemini API 설정은 바뀌지 않습니다. Stock-Trading의 모델 전환·실행 검증은 해당 저장소 README와 `docs/CHANGELOG.md`를 기준으로 합니다.

## 모듈 구조

| 파일 | 역할 |
|---|---|
| `pipeline/main.py` | 오케스트레이터. `--dry-run`, `--index-only`, `--companies`, `--lookback` 지원 |
| `pipeline/dart.py` | DART API 클라이언트 (기업코드 캐시, 공시 목록, 원문 추출) |
| `pipeline/edgar.py` | SEC EDGAR 클라이언트 — 미국 공시. DART와 동일한 형식으로 반환해 하위 파이프라인 재사용 |
| `pipeline/edinet.py` | EDINET 클라이언트 — 일본 공시 (날짜별 조회 → secCode 필터). API 키 필요 |
| `pipeline/summarize.py` | Gemini 요약 (모델명 주입식, 재시도·종목별 실패 격리) |
| `pipeline/embed.py` | 공시 청크 임베딩 → Supabase 저장 (중복 스킵) |
| `pipeline/holdings.py` | 회원 보유 종목·구독자 조회 (수집 개인화의 데이터원) |
| `pipeline/notify.py` | 회원별 맞춤 메일 (중요 공시 키워드 감지, 발송 상한) |
| `pipeline/emailer.py` / `publish.py` | HTML 메일 발송 / 대시보드 JSON 저장 |
| `web/src/app/api/ask` | RAG 질문 답변 (rate limit, 일일 예산 관리) |
| `web/src/app/api/auth` | 회원 가입·로그인·닉네임·설정 (GoTrue REST + httpOnly 쿠키) |
| `web/src/app/api/holdings` | 보유 종목 CRUD (사용자 토큰 → PostgREST, RLS 강제) |
| `web/src/app/api/integration-token` | 로그인 회원의 개인 연동 토큰 발급·재발급·폐기. 원문은 발급 응답에서 한 번만 표시 |
| `web/src/app/api/sync/holdings` | 연동 토큰 인증 전체 스냅샷 API. 회원 ID는 토큰 해시 조회 결과에서만 결정 |
| `web/src/app/api/quotes` | 한·미·일 시세 + 환율 프록시 (교체 가능하게 격리) |
| `web/src/app/api/stocks` | 종목 자동완성 (국가별 필터) |
| `web/src/app/api/collect` | 온디맨드 수집 트리거 (종목명 자동 해석 → Actions 원격 실행) |
| `db/schema*.sql` · `supabase/migrations/*.sql` | pgvector · holdings · 자동매매 성과 · RLS · 권한 (단계별 마이그레이션) |

## Stock-Trading 스냅샷 API

아래 종목·수량·금액·성과는 API 형식을 설명하는 가상 예시이며 운영자의 계좌나 투자 설정이 아닙니다. 이용자는 자신의 증권사·계정유형과 실제 잔고에 맞게 구성합니다. 매매 지표나 전략은 이 서비스가 지정하지 않습니다.

계좌 총자산·현금·날짜별 이력은 별도의 [계좌 자산 API v1](docs/ACCOUNT_EQUITY.md)을 사용합니다. 원·달러·엔의 통화별 현금·주식 평가액과 원화 환산 합계를 지원하며, 미확인 상세는 0으로 채우지 않습니다. 통화별 대조가 안 된 계좌는 검증된 기존 총액·상세만 표시합니다. 기존 분리 이력과 아래 보유종목 API 계약은 보존합니다.
키움의 기존 국내(KRW)·미국(USD) 이력은 별도로 보존하고, 송신 측에서 검증한 원화 총자산은 새 계열로 시작합니다. 한투 계좌 전체자산(KRW)은 국내·해외를 포함하므로 국내 자산을 다시 더하지 않습니다.
상단의 실제 투자(`/portfolio`, 기본)·모의매매(`/portfolio/paper`)에서 화면을 전환합니다. 실제 투자에는 전체·키움·한투와 키움 ISA·한투 ISA 선택이 있으며, 모의는 기존 3개 메뉴를 유지합니다. 선택은 자산·보유종목·비중·자동매매 성과에 함께 적용합니다. 실제 투자에는 현금·통화별 상세와 자산 이력을, 모의매매에는 수신된 증권사별 통합 총액과 수집 시각만 표시합니다. 서로 다른 연결 계좌 묶음은 임의로 합산하지 않습니다.
현금 포함 연동 총자산과 등록 주식 평가는 수집 시각·환율·범위가 다릅니다. 예상 세금·직접 매매 이력은 증권사 필터와 무관한 실계좌 기준이며 실제 투자 화면에서만 제공합니다. ISA는 국내 상장 종목만 등록하므로 일반 해외주식 양도세에는 포함하지 않습니다. 브리핑 상태·백업은 모의를 포함한 전체 포트폴리오 기준입니다.
수집 진단은 `PUT /api/sync/account-status`로 별도 수신합니다. [진단 테이블 마이그레이션](supabase/migrations/20260918012641_account_collection_status.sql)을 먼저 적용해야 합니다. 계좌번호·잔액·원문 오류 대신 정해진 상태 코드만 저장하며 보유종목·금액 이력은 변경하지 않습니다. USD 외 자산이 있으면 누락 합산하지 않고 보류 사유를 표시합니다. 입출금 조정 수익률은 해당 계좌·기간의 입출금 증빙이 필요하며, 자산 관측만 늘어도 검증되지는 않습니다.

포트폴리오에서 발급한 토큰을 로컬 Stock-Trading 러너에만 저장하고 다음 계약으로 호출합니다.
같은 종목도 증권사별 행으로 보내며, 같은 증권사·시장·종목·계정유형 안에서만 수량과 가중평균 단가를 합산합니다.
이 API의 `holdings`는 한 요청에 최대 200행입니다. `20260927114022_holdings_snapshot_capacity.sql`을 DB에 적용한 뒤 웹·송신기를 반영합니다. 전체 목록의 저장 건수가 전송 행 수와 같아야 성공 응답을 반환합니다. 초과분을 잘라 보내면 전체 스냅샷 교체에서 잔고가 누락될 수 있으므로 분할·절삭하지 않습니다. 수동 등록·별도 `broker-holdings`·ISA API의 한도와는 구분합니다.

```http
PUT /api/sync/holdings
Authorization: Bearer sb_sync_...
Content-Type: application/json

{
  "holdings": [
    {
      "market": "KR",
      "stock_code": "005930",
      "stock_name": "삼성전자",
      "quantity": 10,
      "avg_price": 71200,
      "account_type": "live",
      "broker": "KIWOOM"
    }
  ],
  "performance": [
    {
      "broker": "KIWOOM",
      "account_type": "live",
      "all": { "count": 12, "wins": 7, "losses": 4, "draws": 1, "win_rate": 63.64 },
      "month": { "count": 3, "wins": 2, "losses": 1, "draws": 0, "win_rate": 66.67 },
      "realized": {
        "KRW": { "count": 8, "profit_loss": 125000, "return_rate": 4.21 },
        "USD": { "count": 4, "profit_loss": -32.5, "return_rate": -1.84 }
      },
      "excluded_full_exits": 2,
      "updated_at": "2026-09-03T00:00:00Z"
    }
  ]
}
```

`account_type`은 `paper` 또는 `live`, `broker`는 `KIWOOM` 또는 `KIS`입니다.
`holdings`와 `performance`는 모두 필수 배열이며, 빈 배열은 해당 자동 동기화 스냅샷 전체 삭제를 뜻합니다.
보유종목과 성과는 한 트랜잭션에서 함께 교체되고 수동 등록 행과 다른 회원 행은 건드리지 않습니다.
성과는 계좌별 집계값만 받으며 원시 주문·체결내역, `user_id`, 증권사 API 키·비밀번호·계좌번호는 요청
필드가 아니므로 보내면 거부됩니다. 완료 거래가 없거나 승·패 없이 무승부만 있으면 `win_rate`는
`null`입니다. 이 데이터와 `important_sections` 공개 JSON은 참고용이고 자동 주문 조건이 아닙니다.

### ISA 잔고 연동

Stock-Trading의 읽기 전용 자산 수집기에서 `ISA_BROKER=KIS` 또는 `KIWOOM`을 선택하고 해당 ISA 전용 키를 설정합니다. 증권사 API 이용 등록 및 계좌별 권한은 필요합니다. 웹 서버에는 증권사 비밀키를 저장하지 않습니다.

`PUT /api/sync/account-equity` v1 시리즈의 선택 필드 `account_kind: "isa"`는 `live / KRW / account-total-assets`에서만 허용합니다. 이 경우 각 point에는 `isa_holdings: [{code, name, quantity, value}]`가 필수이며 수량·평가금액은 문자열입니다. 최대 200종목, 6자리 종목코드, 중복 없음, 보유종목 합계 및 현금 포함 총자산을 검증합니다. 통화별 상세·기존 breakdown과 혼용하지 않습니다.

`supabase/migrations/20260918052709_isa_account_equity.sql` 적용 후 웹을 배포하고 수집기를 갱신합니다. 실계좌 화면에서 증권사별 ISA 카드와 보유종목을 표시합니다. 등록 보유종목과의 중복 합산, 일반 해외주식 양도세 산정, 주문 실행은 하지 않습니다. 기존 계좌 자산 API·데이터는 그대로 호환됩니다.

### 실계좌 조회 잔고와 직접·자동 구분

`20260918055337_live_holdings_ownership.sql` 적용 후 배포합니다. `PUT /api/sync/broker-holdings`는 같은 연동 토큰으로 `{version:1,snapshots:[{broker,account_kind,market,collected_at,holdings}]}`를 받습니다. `account_kind`는 `general|isa`, `market`은 `KR|US`이며 ISA는 KR만 허용합니다. 종목은 `{stock_code,stock_name,quantity,avg_price,automated_quantity}`입니다. `automated_quantity`는 검증된 자동매매 보유량 또는 미확인 `null`이며 실제 수량보다 클 수 없습니다. 잔고·수량·주문 기록만으로 매수 주체별 평단가를 만들지 않습니다.

- 최신 완전 조회에 성공한 계좌·시장의 잔고를 우선 표시합니다. 성공한 빈 잔고는 0종목, 조회 실패는 이전 기록 유지입니다. 모의 및 다른 계좌는 변경하지 않습니다.
- 수기 입력 원본·매매 이력은 삭제하지 않으며, 같은 조회 범위의 수기 종목은 중복 합산하지 않습니다. 조회 잔고는 수기 수정·삭제 버튼이 없습니다.
- 직접투자와 자동매매가 같은 종목을 보유하면 한 행에서 각각의 수량을 표시합니다. 주문 이력 부재·미확정 주문·수량 충돌은 ‘매수 주체 확인 필요’입니다.
- ISA 수기 등록은 기존 계좌별 장부의 별도 키 `KIS_ISA|KIWOOM_ISA`를 사용하므로 일반계좌의 같은 종목과 매매·정정·백업 복원까지 분리됩니다. 연결된 ISA는 직접 재등록할 필요가 없습니다.
- 브리핑 수집도 RLS가 적용되는 `briefing_holdings` 뷰의 동일한 유효 잔고를 사용합니다. 증권사 최신 조회 잔고는 복원으로 덮어쓰지 않으며 수기 장부만 기존 백업에 포함됩니다.
- `ip_not_registered`는 키움 8050 전용 진단입니다. 등록된 네트워크로 복귀하면 다음 정기 수집에 재시도하며, 기존 정상 금액을 지우지 않습니다.

적용 순서는 DB 마이그레이션 → 웹 배포 → Stock-Trading 읽기 전용 수집기 재시작 → 수신 시각·수량 대조입니다. Git 푸시만으로 로컬 수집기는 갱신되지 않습니다. 웹의 새로고침도 증권사 API 재수집을 요청하지 않습니다. 잔고 연동 때문에 실주문 잠금을 해제할 필요는 없습니다.

‘증권사 조회’는 수집 방식, ‘직접/자동’은 매수 주체입니다. 자동 조회된 직접투자도 직접으로 표시합니다. 이 경로의 개별 종목 조회는 국내·미국 및 ISA 국내 범위이며, JPY 자산 합산이 일본 개별 종목 자동 조회를 뜻하지 않습니다. 잔고만으로 과거 매매·세금용 취득원가를 복원하지 않습니다. 변경 배경과 검증 범위는 [개발 기록](DEVLOG.md#2026-09-18--실계좌-잔고와-매수-주체-분리)에 정리했습니다.

### 전략 비교용 성과

모의계좌의 기존 전체 체결 성과는 유지하고, 선택 필드 `performance[].evaluation`으로 전략 비교용 표본을 함께 수신합니다. 적용 순서는 운영 승인 후 `20260918150648_performance_evaluation.sql` → 웹 배포 → 송신기 활성화입니다. 운영 적용 여부는 별도 확인하며, 이 문서가 적용 완료를 뜻하지 않습니다.

- v1 필드: `version`, `total_count`, `eligible_count`, `excluded_count`, `reason_counts`, `cohorts`. `total_count`는 기존 `all.count`와 같고 비교 가능+제외 건수의 합입니다. 과거 자료·필드 생략은 `NULL`로 저장해 ‘평가자료 미수신’으로 표시합니다.
- 코호트는 64자리 소문자 hex `policy_hash`와 `currency`(KRW/USD)별로 구분하며 최대 100개입니다. `count,wins,losses,draws,win_rate,profit_loss,net_profit_loss,unknown_costs`만 허용합니다. 정책 간 승률을 합산하지 않으며 승률은 무승부 제외입니다.
- 제외 사유는 `MOCK_SESSION_LIMIT`, `SYSTEM_INCIDENT`, `POLICY_CHANGE`, `DATA_INSUFFICIENT`, `EXECUTION_DELAY_UNATTRIBUTED`, `REVIEW_REQUIRED`만 허용합니다. 한 거래의 사유가 여러 개일 수 있어 사유별 합계와 제외 거래 수가 다를 수 있습니다.
- 비용 전 손익과 비용 반영 손익을 구분합니다. `unknown_costs>0`이면 비용 반영 손익은 반드시 `null`입니다. 가상 손익이나 미확인 비용을 0으로 채우지 않습니다.
- 신호·주문·계좌 식별자, 자유 서술 오류, 개인 설정은 받지 않습니다. 기존 RLS 및 원자적 성과 교체·백업 경로를 유지합니다. 롤백 시 송신기 평가자료 전송 중지→이전 웹 복귀 순서를 따르며 추가 nullable 컬럼은 남겨도 기존 경로와 호환됩니다.

## 설계 결정 기록 (요약)

### 로그인·가입 보호

- 모든 `/api/*` 변경 요청은 공통 Proxy에서 같은 출처의 `Origin`을 요구한다. 다른 출처·누락된 Origin과 교차 사이트 요청은 로그인/쿠키 발급 전에 403으로 차단한다. 공개 Q&A의 POST와 Bearer 토큰 전용 Stock-Trading 동기화 PUT만 제외하며, 각 API의 인증·소유자 검사도 그대로 유지한다. 쿠키 인증 API를 스크립트로 호출할 때는 사이트 URL의 Origin을 함께 보내야 한다.
- 웹 회원가입은 [HIBP Pwned Passwords](https://haveibeenpwned.com/API/v3#PwnedPasswords)로 유출 비밀번호를 차단한다. 서버에서 SHA-1 해시 앞 5글자만 전송하고 응답 패딩을 사용한다. 비밀번호·전체 해시·이메일은 HIBP에 보내지 않는다. 조회 실패 시 가입만 잠시 중단하고 기존 로그인은 유지한다. SHA-1은 조회 프로토콜용이지 비밀번호 저장 방식이 아니다.
- 현재 Supabase 무료 요금제에는 [기본 유출 비밀번호 보호(Pro 이상)](https://supabase.com/docs/guides/auth/password-security)가 없어 Advisor 경고는 남는다. 위 검사는 **웹 가입 경로의 보완책**이며 직접 Supabase Auth API를 통한 가입·비밀번호 변경이나 기존 비밀번호까지 보호하지 않는다. 유료 전환 없이 경고를 숨기거나 해결됐다고 표시하지 않는다.

### 포트폴리오 계산·거래 기록 기준

- 실계좌 합계에 모의계좌는 포함하지 않는다. 같은 증권사의 직접 등록과 자동 실계좌는 비중을 함께 계산한다.
- 시세가 없는 종목은 평가합계에서 제외하고 반영 종목 수를 표시한다. 비중은 해당 종목의 매입가를 이용한 추정값이라고 안내하며, 환율도 없으면 비중을 계산하지 않는다.
- 상단 매입가는 **현재 환율로 환산한 매입가**다. 원화 손익/누적성과 환산은 참고용이고 실제 환차손익, 수수료, 세금은 포함하지 않는다. 자동매매 누적성과의 JPY 항목은 추가하지 않았다.
- 등록 주식 합계에는 원화 환산액과 통화별 원금액(KRW/USD/JPY)을 함께 표시한다. 환율이 없더라도 외화 원금액은 유지하며, 일부 시세만 있으면 일부 합계임을 표시한다.
- [미국·일본 예상 세금](docs/PORTFOLIO_TAX.md)은 **실계좌의 기록된 연간 매도손익을 자동 집계**한다. 직접 매매 이력과 Stock-Trading의 실계좌 매도 집계(부분 매도 포함)를 합치고, 2026년 일반 과세·공제 250만 원 합산 1회를 가정한다. 기본 결과는 현재 환율·비용 전 참고 추정으로 세무 신고용이 아니다. 모의·국내주식·배당·특례는 제외한다. 선택적 직접 보정값은 저장하지 않는다.
- 기존 ‘종목 등록’은 잔고 보정용이다. ‘직접 투자 · 매매 이력’은 기능 적용 당시 잔고를 시작점으로 거래일 순서(같은 날은 입력 시각 순서)로 계산한다. 별도로 직접 보정한 잔고는 해당 시점의 절대 기준으로 유지된다. 시작 잔고에 이미 포함된 과거 매수를 중복 입력하면 안 된다.
- 모든 과거 거래를 정정·취소할 수 있고 이후 매매, 잔고, 평단, 실현손익도 함께 다시 계산한다. 최초 입력과 정정 사유·변경 이력은 보존하며, 잔고가 부족해지는 정정은 전체 취소한다. 같은 요청 ID 재전송은 중복 처리하지 않는다. 잔고 삭제는 매도가 아니며 8초 안에 취소할 수 있다.
- 수집/메일 상태는 기능 적용 이후부터 기록된다. 메일 전달 완료는 SMTP 접수 기준으로, 수신함 도착을 보장하는 표시는 아니다.

웹 전용 `POST /api/manual-trades`는 로그인 세션으로 인증한다. 필수 필드는 `request_id`(UUID), `market`, `stock_code`, `stock_name`, `broker`, `side`(`BUY`/`SELL`), `quantity`, `price`, `traded_on`(YYYY-MM-DD)이다. 사용자 ID는 검증된 세션에서만 정한다. `GET /api/manual-trades`는 최근 50건과 전체 매도 집계를 반환하며 `before` 커서로 이전 이력을 조회한다.
`PATCH /api/manual-trades`는 `request_id`, `trade_id`, `expected_revision`, `trade`(위 거래 필드에서 request_id 제외), `cancelled`, `reason`을 받는다. `GET /api/manual-trades?trade_id=...`로 정정 이력을 확인한다.
기존 `PUT /api/sync/holdings` 계약과 `important_sections`는 변경하지 않았다. Stock-Trading의 추가 수정은 필요 없다.

### 공시 재처리·백업

종목별 마지막 수집 성공 시점부터 누락 기간을 다시 조회한다. 공시별 본문·요약·발송 대기열과 수신자별 전달 기록을 저장하고, SMTP 결과가 불명확하면 Gmail 보낸편지함에서 **앱 전용 Message-ID**를 검색한 뒤 재시도한다. 이전 버전 메일은 승인된 범위인 발신자·수신자·이 앱의 브리핑 제목·공시 접수번호가 모두 일치하는지 검색해 중복을 제외한다. 검색 결과의 ID만 사용하며 메일 제목·본문을 내려받지 않는다. SEC는 같은 공시의 첨부자료까지, EDINET은 XBRL/HTML 또는 PDF 원문을 읽는다. 원문 조회 실패는 ‘공시 없음’이 아니며 제목만 보고 AI 요약을 만들지 않는다.

포트폴리오에서 잔고·매매 CSV와 JSON 백업을 내려받을 수 있다. JSON 복원은 미리보기·교체 확인 후 실행하며 복원 직전 상태를 따로 보관한다. 자동 암호화 백업은 배포자가 보관 위치·주기·공개 범위를 검토한 뒤 설정한다. 제공된 워크플로는 GitHub Actions에 암호문만 30일 보관하며 격리 PostgreSQL에서 복원 대조한다. 범위와 복구 절차는 [복구 운영 문서](docs/RECOVERY_WORK.md)를 참고한다.

자세한 배경은 [DEVLOG.md](DEVLOG.md) 참고.

- **GitHub Actions를 서버로**: public 저장소 무료 무제한 → 유지비 0원 배치.
- **실패 격리 원칙**: 종목·회원·API 하나의 실패가 전체를 멈추지 않는다.
- **비밀은 서버에만**: `NEXT_PUBLIC_` 금지, httpOnly 쿠키 세션, RLS로 행 단위 접근 제어.
- **공개 최소화**: 비동의 보유종목도 개인 메일·RAG 수집에는 사용하지만 `docs/data`에는 포함하지 않음.
- **교체 가능성 격리**: 비공식 시세 API는 `/api/quotes` 한 파일에 가둠 — 공식 API 전환 시 이 파일만 교체.
- **수익률은 현지 통화, 평가액은 원화**: 주가 변동과 환율 변동을 한 숫자에 뭉개지 않는다.

## 실행

관심 종목, 수신 주소, 모델과 호출 예산은 배포자가 선택한다. 예시 파일은 개인 운영 설정을 복제하는 용도가 아니다. `watchlist.yaml`은 공개 수집 목록이므로 비공개 보유종목은 로그인 후 포트폴리오에 등록하고 공개 동의 여부를 직접 선택한다. 정기 실행 시간은 제공된 워크플로의 기본값이며 배포 환경에 맞게 조정할 수 있다.

```bash
# 파이프라인 (로컬)
python -m pipeline.main --dry-run                     # 미리보기 (발송 없음)
python -m pipeline.main                               # 전체 실행
python -m pipeline.main --index-only --companies "현대차" --lookback 90   # 특정 종목 인덱싱만

# 웹 (web/)
npm run dev          # 로컬 개발
npm run typecheck && npm run lint && npm run test:api  # 검증
```

## 로드맵

- [x] Phase 1: 공시 수집 → AI 요약 → 메일 브리핑 자동화
- [x] Phase 2-1: 공시 임베딩 + pgvector 인덱싱
- [x] Phase 2-2: RAG Q&A 웹앱 + Vercel 배포
- [x] Phase 3: 회원(로그인) · 포트폴리오(수익률·비중) · 회원별 맞춤 알림
- [x] Phase 3.5: 보유 종목 기반 수집 개인화 · 온디맨드 수집 · 종목 자동완성
- [x] Phase 4: 미국·일본 주식 (해외 시세 + 환율 자동 환산)
- [x] Phase 5-1: 미국 공시 (SEC EDGAR — 8-K/10-Q/10-K 및 실제 내부자 매수·매도 Form 4 수집·한국어 요약·RAG 합류)
- [x] Phase 5-2: 일본 공시 (EDINET — 날짜별 조회 + secCode 필터, API 키 필요)
- [ ] Phase 6: 구독 결제 실험 (시세의 공식 API 전환 검토)

---
*본 프로젝트의 요약·답변은 투자 권유가 아니며, 투자 판단의 책임은 이용자 본인에게 있습니다.*
