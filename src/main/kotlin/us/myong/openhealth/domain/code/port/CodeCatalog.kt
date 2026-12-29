package us.myong.openhealth.domain.code.port

import us.myong.openhealth.domain.code.model.CodeKey
import us.myong.openhealth.domain.code.model.Designation
import us.myong.openhealth.domain.code.model.HiraRestrictions
import us.myong.openhealth.domain.code.model.Mapping
import us.myong.openhealth.domain.code.model.MedicalCode

/** One immutable catalog release. A version below identifies a source within that release. */
public interface CodeCatalog {
    public val entries: List<MedicalCode>

    public fun find(key: CodeKey): MedicalCode?

    public fun versions(
        system: String,
        code: String,
    ): List<MedicalCode>

    public fun labels(key: CodeKey): List<Designation>

    public fun mappings(key: CodeKey): List<Mapping>

    public fun restrictions(key: CodeKey): HiraRestrictions?

    public fun localized(
        key: CodeKey,
        language: String,
    ): List<Designation>

    public fun search(
        text: String,
        language: String? = null,
        system: String? = null,
        version: String? = null,
        includeRelated: Boolean = false,
    ): List<Designation>
}
