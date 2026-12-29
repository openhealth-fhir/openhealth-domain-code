package us.myong.openhealth.domain.code.service

import us.myong.openhealth.domain.code.model.Designation
import us.myong.openhealth.domain.code.model.LabelRole
import java.text.Normalizer
import java.util.Locale

public object DesignationPolicy {
    private val spaces = Regex("""[\s\p{Zs}]++""")

    /** Fall back from a regional tag to its base language only when no more specific labels exist. */
    public fun localized(
        labels: List<Designation>,
        language: String,
    ): List<Designation> {
        val available = labels.filter { it.role == LabelRole.PREFERRED || it.role == LabelRole.SYNONYM }
        val tag = language.lowercase(Locale.ROOT)
        return available
            .filter { it.language.equals(tag, true) }
            .ifEmpty {
                available.filter { it.language.equals(tag.substringBefore('-'), true) }
            }.sortedBy { it.role }
    }

    public fun search(
        labels: List<Designation>,
        text: String,
        language: String? = null,
        system: String? = null,
        version: String? = null,
        includeRelated: Boolean = false,
    ): List<Designation> {
        val candidates =
            labels.filter {
                normalize(it.text) == normalize(text) &&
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

    public fun normalize(text: String): String =
        Normalizer
            .normalize(text, Normalizer.Form.NFC)
            .trim()
            .replace(spaces, " ")
            .lowercase(Locale.ROOT)
}
