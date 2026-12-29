# openhealth-domain-code

의료 코드와 명칭을 오프라인으로 조회하는 Kotlin 라이브러리다. 식별자는 코드체계 URI, 버전, 원문 코드 세 값으로 구성한다. 같은 이름을 쓰는 서로 다른 검사와 과거 표기를 검색할 수 있다. 임상적 동등성, 수가 유효성, 진단이나 청구 가능 여부는 자동으로 판정하지 않는다.

## 수록 범위

| 출처 | 수록 내용 | 주의점 |
| --- | --- | --- |
| 심평원 상병마스터 2026-03-31 | KCD 9차 개정 반영 78,197행, 상병기호 44,846개, 한·영 명칭 | 청구용 기호에 점을 넣거나 빼지 않는다. 불완전·주상병 불가 표지는 별도 조회한다. |
| 심평원 의료행위 통계 2025 | 형식에 맞는 5자리 행위코드 9,898개 | 통계에서 관측한 코드다. 현행 수가표나 행위명은 미포함이다. |
| 국립소록도병원 2024-08-29 | 약품 81,275개, 주성분 13,411개, 효능 분류 145개 | 종료약 28개를 보존했다. 약품코드는 기관 전용이다. |
| KR Core | 7개 완전 수록 코드체계 229개 항목 | 진료과·기관·보험·자격·예방접종·상병 및 처치 분류를 포함한다. |
| HL7 FHIR | R4와 R5 자체 CodeSystem 및 선별한 ValueSet 참조 | 외부 체계의 참조는 해당 판의 발행·활성 근거가 아니다. |
| LOINC | 중복 버전 제외 6,749개 코드 | FHIR 참조와 기존 도메인 스냅샷이다. 전체 릴리스는 별도 입력한다. |
| UCUM | Essence 2.3의 기초 단위 7개, 단위 313개, 접두어 24개 및 예시·참조 | 단위 코드 1,471개와 별도 접두어 체계다. 임의의 복합식 검증·변환은 제공하지 않는다. |

기본 빌드에는 169,304개 버전별 항목, 332,822개 출처별 명칭, 146,470개 관계가 들어 있다. 한국어, 영어, 일본어, 중국어, 스페인어, 프랑스어, 이탈리아어, 네덜란드어, 러시아어, 아랍어가 항목별로 다르게 제공된다. 모든 항목에 모든 언어가 있지는 않다. 명칭은 번역본·약어·과거 명칭·관련어로 구분한다. 한글과 영문 원자료의 오류 및 공백도 확인해야 하므로 원문 코드의 선행 0과 공백은 보존한다.

[출처와 이용 조건](sources/NOTICE.md) · [검토와 검증](REVIEW.md) · [레거시 위치별 대조표](data/legacy-audit.tsv)

## 조회

```kotlin
import us.myong.openhealth.domain.code.model.CodeKey
import us.myong.openhealth.domain.code.model.CodeSystem
import us.myong.openhealth.domain.code.service.Terminology

val key = CodeKey(CodeSystem.HIRA_KCD9.uri, "20260331", "I10")
val entry = Terminology.find(key)
val names = Terminology.localized(key, "ko-KR")
val restrictions = Terminology.restrictions(key)
val oldName = Terminology.search("소아과", "ko", CodeSystem.KR_HIRA_MEDICAL_DEPARTMENT.uri)
val versions = Terminology.versions(CodeSystem.LOINC.uri, "29463-7")
val history = Terminology.mappings(CodeKey(CodeSystem.LEGACY_KCD.uri, "snapshot", "I10"))
```

- 정확한 코드가 없으면 find는 null을 반환한다. 호출자는 미등록 CodeKey를 보존한다. 버전을 모르면 versions로 후보를 얻는다. fhir-4.0.1, fhir-5.0.0, snapshot 등은 수록 자료의 식별자이며 외부 용어집의 버전으로 내보내면 안 된다.
- search는 NFC, 공백 및 대소문자를 정리한 명칭 검색이다. 단위와 언어 미지정 기호는 원문이 일치해야 한다. 관련어는 includeRelated를 켰을 때만 반환된다. localized는 약어·과거 명칭·관련어를 제외한다. 지정 언어가 없으면 기본 언어 태그로 한 차례 조회한다.
- 관계의 INGREDIENT와 CLASSIFICATION은 제품과 속성의 관계다. 나머지 후보는 원문 대조가 필요하며 자동 치환에 쓰지 않는다. PUBLISHED는 자료 수록 여부만 나타낸다.
- JVM 초기화 메서드 크기를 제한하기 위해 빌드 시 최대 200개씩 enum을 생성한다. 영속화에는 CodeKey를 사용한다. enum 이름이나 순번은 배포본마다 바뀔 수 있다. 코드체계 등록만으로 모든 코드가 수록되지는 않는다.

## 빌드 및 버전 추가

JDK 25와 Python 3.10 이상을 사용한다. 기본 명령은 `./gradlew check ktlintCheck jar`이다. 기본 TSV가 포함되어 있어 용어집을 다운로드하지 않는다. 생성된 enum 소스는 build/generated/catalog 아래에 있다.

[공식 LOINC](https://loinc.org/downloads/)의 사용 가능한 배포본을 추가하는 예시다.

```sh
python3 scripts/import_loinc.py Loinc.csv 2.83 --map MapTo.csv --translation ko-KR ko.csv --history old.csv
./gradlew -PloincReleases=2.83 check jar
```

선택 인수는 생략할 수 있다. 입력은 UTF-8 CSV다. 원본 필수 열은 LOINC_NUM, STATUS, LONG_COMMON_NAME이다. 번역은 LOINC_NUM, LONG_COMMON_NAME, 과거 명칭은 LOINC_NUM, LANGUAGE, LABEL, 교체 후보는 LOINC, MAP_TO를 사용한다. 관련어는 동의어로 승격하지 않는다. 과거 배포본에서 사라진 코드는 그 배포본도 가져와야 조회할 수 있다. 버전 간 교체는 대상 판을 먼저 가져오고 이전 판 입력 시 --map-target-version을 사용한다. 두 판 모두 -PloincReleases=2.82,2.83처럼 지정한다.

local-releases는 Git에서 제외된다. 명시적으로 선택한 빌드는 local-licensed 분류의 JAR에 추가 자료가 포함된다. 배포 권한을 확인해야 한다. 전체 SNOMED CT, 전국 단위 의약품·치료재료 EDI 및 모든 기관의 자체 코드는 포함하지 않는다.

## 자동 수집과 갱신

[Refresh public terminology](.github/workflows/update.yml)는 매주 월요일 한국시간 05시 17분에 실행하도록 예약했다. GitHub Actions에서 main을 대상으로 직접 실행할 수도 있다. 공개 출처는 [이용 조건](sources/NOTICE.md)의 심평원 상병마스터, 의료행위 통계, 국립소록도병원 의약품정보, UCUM Essence다. 기준 시점의 수록량은 위 표를 따르며 이후 추가된 판은 releases 아래의 release.json에 기록한다.

1. 공개 자료의 배포일 또는 UCUM 판과 SHA-256을 확인한다. 동일하면 추가하지 않는다. 기존 판의 내용 변경, 판 역행, 예상과 다른 형식, 국내 자료의 이용 조건 변경 또는 기준 건수의 90~125%를 벗어나는 경우 중단한다.
2. 새 판을 별도 디렉터리에 정리하고 기존 판을 보존한다. 새 상병기호에 과거 매핑을 자동 상속하지 않는다. 새 의료행위 통계는 원문 배포일을 판으로 사용한다.
3. 카탈로그 생성과 테스트, 구조·서식 검사, JAR 빌드가 모두 성공한 경우에만 releases 변경분을 main에 푸시한다. 원격이 먼저 바뀌거나 브랜치 정책이 거부하면 덮어쓰지 않는다.

로컬 재현 명령은 `python3 -B scripts/collect.py` 다음 `./gradlew check ktlintCheck jar`다. 고정판 FHIR, KR Core, UCUM 예시 표, 레거시와 별도 계약이 필요한 LOINC 전체판은 이 작업에서 갱신하지 않는다. 예약 작업에는 환자 자료, 운영 DB 연결, 개인 액세스 토큰이 필요하지 않다.

조회 계약은 `us.myong.openhealth.domain.code.port.CodeCatalog`다. 기본 구현은 Terminology이고, [JDBC 어댑터](https://github.com/hwajin-me/openhealth-infrastructure-db-code)는 같은 검색 규칙을 사용한다. 새 JAR을 애플리케이션이 채택하고 DB에 설치·활성화하는 시점은 별도로 관리한다.
