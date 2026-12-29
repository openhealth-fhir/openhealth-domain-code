package us.myong.openhealth.domain.code.service

import us.myong.openhealth.domain.code.model.CodeKey
import us.myong.openhealth.domain.code.model.Designation
import us.myong.openhealth.domain.code.model.GeneratedCatalog
import us.myong.openhealth.domain.code.model.HiraRestrictions
import us.myong.openhealth.domain.code.model.LabelRole
import us.myong.openhealth.domain.code.model.Mapping
import us.myong.openhealth.domain.code.model.MedicalCode
import us.myong.openhealth.domain.code.model.Relation
import java.text.Normalizer
import java.util.Locale

/** Offline catalogue. Codes are exact. A label search returns every matching designation with provenance. */
public object Terminology {
    public val entries: List<MedicalCode> by lazy { GeneratedCatalog.entries() }
    private val exact by lazy { entries.associateBy { it.key }.also { check(it.size == entries.size) } }
    private val byCode by lazy { entries.groupBy { it.key.system to it.key.code } }
    private val spaces = Regex("""[\s\p{Zs}]++""")
    private val labels by lazy {
        rows("labels") { row ->
            Designation(term(row), row[3], LabelRole.valueOf(row[4]), row[5], row[6])
        }
    }
    private val byTerm by lazy { labels.groupBy { it.term.key } }
    private val byText by lazy { labels.groupBy { normalize(it.text) } }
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

    public fun find(key: CodeKey): MedicalCode? = exact[key]

    /** Multiple matching versions are returned together. There is no implicit latest version. */
    public fun versions(
        system: String,
        code: String,
    ): List<MedicalCode> = java.util.List.copyOf(byCode[system to code].orEmpty())

    public fun labels(key: CodeKey): List<Designation> = java.util.List.copyOf(byTerm[key].orEmpty())

    public fun mappings(key: CodeKey): List<Mapping> = java.util.List.copyOf(mappings[key].orEmpty())

    public fun restrictions(key: CodeKey): HiraRestrictions? = restrictions[key]

    /** Fall back from a regional tag to its base language only when no more specific labels exist. */
    public fun localized(
        key: CodeKey,
        language: String,
    ): List<Designation> {
        val available = labels(key).filter { it.role == LabelRole.PREFERRED || it.role == LabelRole.SYNONYM }
        val tag = language.lowercase(Locale.ROOT)
        return available
            .filter { it.language.equals(tag, true) }
            .ifEmpty {
                available.filter { it.language.equals(tag.substringBefore('-'), true) }
            }.sortedBy { it.role }
    }

    public fun search(
        text: String,
        language: String? = null,
        system: String? = null,
        version: String? = null,
        includeRelated: Boolean = false,
    ): List<Designation> {
        val candidates =
            byText[normalize(text)].orEmpty().filter {
                (system == null || it.term.key.system == system) &&
                    (version == null || it.term.key.version == version) &&
                    (includeRelated || it.role != LabelRole.RELATED) &&
                    (it.language != "und" && it.term.key.system != "http://unitsofmeasure.org" || it.text == text)
            }
        if (language == null) return candidates
        return candidates.groupBy { it.term.key }.values.flatMap { matches ->
            matches.filter { it.language.equals(language, true) }.ifEmpty {
                matches.filter { it.language.equals(language.substringBefore('-'), true) }
            }
        }
    }

    private fun normalize(text: String): String =
        Normalizer
            .normalize(text, Normalizer.Form.NFC)
            .trim()
            .replace(spaces, " ")
            .lowercase(Locale.ROOT)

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
