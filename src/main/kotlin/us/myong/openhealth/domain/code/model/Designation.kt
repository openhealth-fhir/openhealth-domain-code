package us.myong.openhealth.domain.code.model

public data class Designation(
    public val term: MedicalCode,
    public val language: String,
    public val role: LabelRole,
    public val text: String,
    public val source: String,
)
