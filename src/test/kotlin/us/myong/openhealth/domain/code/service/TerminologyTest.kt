package us.myong.openhealth.domain.code.service

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import us.myong.openhealth.domain.code.model.CodeKey
import us.myong.openhealth.domain.code.model.CodeStatus
import us.myong.openhealth.domain.code.model.CodeSystem
import us.myong.openhealth.domain.code.model.LabelRole
import us.myong.openhealth.domain.code.model.Relation
import java.text.Normalizer

class TerminologyTest :
    FunSpec({
        val t = Terminology
        val hira = CodeSystem.HIRA_KCD9.uri
        val loinc = CodeSystem.LOINC.uri
        val ucum = CodeSystem.UCUM.uri
        val weight = CodeKey(loinc, "snapshot", "29463-7")
        val department = CodeSystem.KR_HIRA_MEDICAL_DEPARTMENT.uri
        test("every generated constant has one exact identity and all links resolve") {
            t.entries.all { it is Enum<*> && t.find(it.key) === it } shouldBe true
            t.entries.count { it.key.system == hira && it.key.version == "20260331" } shouldBe 44846
            t.entries.filter { it.key.system == hira && it.key.version == "20260331" }.all {
                t.restrictions(it.key) != null && t.localized(it.key, "ko").isNotEmpty()
            } shouldBe true
        }
        test("KCD synonyms are many to one with explicit claim flags") {
            val code = CodeKey(hira, "20260331", "A000")
            t.localized(code, "ko-KR").size shouldBe 2
            t
                .search("Classical cholera", "en-US", hira, code.version)
                .single()
                .term.key shouldBe code
            t.restrictions(code.copy(code = "A00"))?.incomplete shouldBe true
            t.restrictions(code.copy(version = "unknown")) shouldBe null
            t.find(code.copy(code = "A00.0")) shouldBe null
        }
        test("Korean legacy notation remains a candidate with separate identity") {
            val key = CodeKey(CodeSystem.LEGACY_KCD.uri, "snapshot", "E11")
            val mapping = t.mappings(key).single()
            mapping.relation shouldBe Relation.LEGACY_CANDIDATE
            mapping.to.key shouldBe CodeKey(hira, "20260331", "E11")
            t.find(key)?.status shouldBe CodeStatus.LEGACY
        }
        test("department leading zeros and old names survive") {
            val old = t.search("소아과", "ko-KR", department).single()
            old.role shouldBe LabelRole.HISTORICAL
            old.term.key.code shouldBe "11"
            t.localized(old.term.key, "ko").single().text shouldBe "소아청소년과"
            t
                .versions(department, "01")
                .single()
                .key.code shouldBe "01"
            t
                .versions(department, "1")
                .single()
                .key.code shouldBe "1"
        }
        test("multilingual search preserves collisions and historical source labels") {
            for (word in listOf("몸무게", "체중", "体重", "body WEIGHT", "وزن الجسم", "Peso corporal")) {
                t.search(word, system = loinc).any { it.term.key == weight } shouldBe true
            }
            val decomposed = Normalizer.normalize("혈색소", Normalizer.Form.NFD)
            t
                .search(decomposed, "ko")
                .map { it.term.key.system }
                .distinct()
                .size
                .let { it > 1 } shouldBe true
            t.localized(weight, "de-DE").isEmpty() shouldBe true
            t.search("심장마비").none { it.role == LabelRole.RELATED } shouldBe true
            t.search("심장마비", includeRelated = true).any { it.role == LabelRole.RELATED } shouldBe true
        }
        test("UCUM codes and symbol aliases never fold case") {
            t.versions(ucum, "mg/dL").isNotEmpty() shouldBe true
            t.versions(ucum, "MG/DL").isEmpty() shouldBe true
            t.search("mmHg", system = ucum).any { it.term.key.code == "mm[Hg]" } shouldBe true
            t.search("MMHG", system = ucum).isEmpty() shouldBe true
            t.versions(ucum, "m").any { it.key.version == "2.3" } shouldBe true
        }
        test("release references do not assert current LOINC validity") {
            t.versions(loinc, weight.code).size.let { it >= 2 } shouldBe true
            t.find(weight)?.status shouldBe CodeStatus.UNVERIFIED
            t.find(weight.copy(version = "unknown")) shouldBe null
            t
                .mappings(CodeKey("urn:openhealth:legacy:Esi", "legacy", "ESI1002"))
                .single()
                .to.key shouldBe weight
        }
        test("hospital drugs distinguish stopped products and ingredient relationships") {
            val key = CodeKey(CodeSystem.SOROKDO_DRUG.uri, "20240829", "J01GB04-00003")
            t
                .mappings(key)
                .single { it.relation == Relation.INGREDIENT }
                .to.key.code shouldBe "179402BIJ"
            t.entries.count {
                it.key.system == key.system && it.key.version == key.version && it.status == CodeStatus.INACTIVE
            } shouldBe 28
        }
    })
