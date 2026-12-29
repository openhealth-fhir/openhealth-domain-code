package us.myong.openhealth.domain.code.model

/** Only explicit N markers. An absent marker is not authorization to submit a claim. */
public data class HiraRestrictions(
    public val incomplete: Boolean,
    public val primaryDiagnosisProhibited: Boolean,
)
