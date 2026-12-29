package us.myong.openhealth.domain.code.service

import us.myong.openhealth.domain.code.model.CodeKey
import us.myong.openhealth.domain.code.model.Designation
import us.myong.openhealth.domain.code.model.GeneratedCatalog
import us.myong.openhealth.domain.code.model.HiraRestrictions
import us.myong.openhealth.domain.code.model.LabelRole
import us.myong.openhealth.domain.code.model.Mapping
import us.myong.openhealth.domain.code.model.MedicalCode
import us.myong.openhealth.domain.code.model.Relation
import us.myong.openhealth.domain.code.port.CodeCatalog

/** Offline catalogue. Codes are exact. A label search returns every matching designation with provenance. */
public object Terminology : CodeCatalog {
    override val entries: List<MedicalCode> by lazy { GeneratedCatalog.entries() }
    private val exact by lazy { entries.associateBy { it.key }.also { check(it.size == entries.size) } }
    private val byCode by lazy { entries.groupBy { it.key.system to it.key.code } }
    private val labels by lazy {
        rows("labels") { row ->
            Designation(term(row), row[3], LabelRole.valueOf(row[4]), row[5], row[6])
        }
    }
    private val byTerm by lazy { labels.groupBy { it.term.key } }
    private val byText by lazy { labels.groupBy { DesignationPolicy.normalize(it.text) } }
    private val mappings by lazy {
        rows(
            "links",
        ) { row -> Mapping(term(row), Relation.valueOf(row[3]), term(row, 4), row[7]) }.groupBy { it.from.key }
    }
    private val restrictions by lazy {
        rows("hira-flags") { row ->
            term(row).key to HiraRestrictions(row[3] == "N", row[4] == "N")
        }.toMap()
    }

    override fun find(key: CodeKey): MedicalCode? = exact[key]

    /** Multiple matching versions are returned together. There is no implicit latest version. */
    override fun versions(
        system: String,
        code: String,
    ): List<MedicalCode> = java.util.List.copyOf(byCode[system to code].orEmpty())

    override fun labels(key: CodeKey): List<Designation> = java.util.List.copyOf(byTerm[key].orEmpty())

    override fun mappings(key: CodeKey): List<Mapping> = java.util.List.copyOf(mappings[key].orEmpty())

    override fun restrictions(key: CodeKey): HiraRestrictions? = restrictions[key]

    override fun localized(
        key: CodeKey,
        language: String,
    ): List<Designation> = DesignationPolicy.localized(labels(key), language)

    override fun search(
        text: String,
        language: String?,
        system: String?,
        version: String?,
        includeRelated: Boolean,
    ): List<Designation> =
        DesignationPolicy.search(
            byText[DesignationPolicy.normalize(text)].orEmpty(),
            text,
            language,
            system,
            version,
            includeRelated,
        )

    private fun term(
        row: List<String>,
        index: Int = 0,
    ): MedicalCode = exact.getValue(CodeKey(row[index], row[index + 1], row[index + 2]))

    private fun <T> rows(
        file: String,
        parse: (List<String>) -> T,
    ): List<T> {
        val input = checkNotNull(javaClass.getResourceAsStream("/openhealth/domain/code/$file.tsv"))
        return input.bufferedReader().useLines { lines -> lines.map { parse(it.split('\t')) }.toList() }
    }
}
