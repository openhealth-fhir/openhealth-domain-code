package us.myong.openhealth.domain.code.model

/** Review this mapping against the source release. No automatic substitution. */
public data class Mapping(
    public val from: MedicalCode,
    public val relation: Relation,
    public val to: MedicalCode,
    public val source: String,
)
