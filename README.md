# 종합 관리 비서 (Streamlit)

재테크(카드·금리·대출), 쇼핑 적립, 여행(마일리지·항공권), 건강(혈압) 관리를 한 화면에서 보는 개인용 웹앱입니다.

## 폴더 구조

```
app.py                         Streamlit 진입점 (수동 갱신 버튼 포함)
web/index.html                 앱 화면 (HTML/JS 한 파일)
data/*.json                    앱이 읽는 데이터 (home, cards, rates, loans, shopping, travel)
collector/fss.py               금감원 오픈API 수집기
collector/kfcc.py              새마을금고 금리 수집기
collector/cofix.py             COFIX 수집기
collector/update.py            data/*.json 갱신 스크립트
.github/workflows/daily-update.yml   매일 05:00(KST) 자동 갱신
.streamlit/secrets.toml.example      시크릿 예시
```

## 배포 순서

1. **금감원 오픈API 인증키 발급**: [금융상품한눈에](https://finlife.fss.or.kr) → 오픈API → 인증키 신청(무료).
2. **GitHub 저장소 만들기**: 이 폴더 전체를 올립니다. 가족 정보가 들어갈 수 있으니 **비공개(Private) 저장소**를 권장합니다.
3. **GitHub 시크릿 등록**: 저장소 Settings → Secrets and variables → Actions → New repository secret
   - 이름 `FSS_API_KEY`, 값 = 1번 인증키
4. **자동 갱신 확인**: Actions 탭 → `daily-data-update` → Run workflow 로 한 번 실행해 `data/` 가 커밋되는지 확인합니다.
5. **Streamlit Community Cloud 배포**: [share.streamlit.io](https://share.streamlit.io) → Create app → 저장소·브랜치(main)·`app.py` 선택
   - Advanced settings → Secrets 에 `.streamlit/secrets.toml.example` 내용을 실제 값으로 바꿔 붙여 넣습니다.
6. 이후 매일 05:00 Action 이 데이터를 커밋하면 Streamlit 앱이 자동으로 새 데이터를 읽습니다.

로컬 실행:

```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # 값 채우기
streamlit run app.py
```

## 갱신 방식

| 데이터 | 방식 | 출처 |
| --- | --- | --- |
| 은행·인터넷은행 예금/적금, 주택담보대출 | 자동 (매일 + 수동 갱신) | 금감원 오픈API (`FSS_API_KEY`) |
| 새마을금고 금고별 예금/적금 | 자동 | 새마을금고중앙회 금고 금리 페이지 (`KFCC_REGION`, `KFCC_CITIES`) |
| COFIX | 자동 (월 1회 값 변경) | 은행연합회 소비자포털 |
| 신협, 파킹통장, 정책대출 기준 | `data/rates.json`, `data/loans.json` 직접 수정 | 신협 금리비교 공시, 기금 공고 |
| 카드, 쇼핑 적립, 항공 좌석 | `data/cards.json`, `data/shopping.json`, `data/travel.json` 직접 수정 | 카드사·플랫폼·항공사 |

- 새마을금고·COFIX 수집기는 공식 API가 아닌 공개 웹페이지를 읽습니다. 사이트 구조가 바뀌면 해당 출처만 실패하고 이전 값이 유지되며, Actions 로그에 "실패"로 남습니다.
- 출처별로 따로 갱신됩니다. 금감원 데이터가 들어오면 직접 넣은 은행 예금·적금 항목은 자동으로 대체되고, 파킹통장·신협 항목은 그대로 남습니다.
- 화면 위 **데이터 수동 갱신** 버튼은 같은 수집을 즉시 실행합니다. Streamlit Cloud 서버의 파일은 재시작 시 초기화되므로, 영구 반영은 매일 Action 의 커밋으로 이뤄집니다.
- 카드 피킹률은 관리비·통신·공과금 중심 소비를 가정한 **추정치**입니다 (`cards.json`의 `estimate: true`).
- 항목에 `"sample": true` 가 있으면 화면에 "샘플 데이터" 표시가 뜹니다. 현재 항공 좌석(`travel.json`)만 샘플입니다.

## 데이터 형식 요약

- 링크: 각 항목의 `url` 에 `https://` 주소를 넣으면 앱에 바로가기 버튼이 생깁니다.
- `rates.json` products: `kind`(deposit/savings/parking), `group`(bank1/internet/shinhyup/mg), `inst`, `product`, `max`, `base`, `region`, `cond`, `url`
- `loans.json`: `cofix`(newAmt, balance, newBalance, history[12]), `mortgages`[], `policy.didimdol/special`
- `cards.json`: `issuers[].cards[]` 의 `picking`(실적 구간별 피킹률 %), `annualFee`, `status`, `mgmtFee`, `utility`, `giftCard`, `url` / `combos`(구간별 추천 조합)
- `travel.json`: `routes.<목적지>.<KE|OZ>` 의 `month`, `levels`(일자별 좌석 단계 0~3), `classes`

## 개인 기록

건강 기록(혈압·복약·걷기)과 앱 설정은 **사용하는 기기의 브라우저**에 저장됩니다. 다른 기기와 공유되지 않으며, 브라우저 데이터를 지우면 사라집니다.

> 이 앱은 정보 정리용이며 금융 상품 가입이나 의학적 진단·처방을 대신하지 않습니다.
