package us.myong.openhealth.domain.code.model

public interface MedicalCode {
    public val key: CodeKey
    public val status: CodeStatus
    public val source: String
}
