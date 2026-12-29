package us.myong.openhealth.domain.code.model

/** Exact storage identity. Keep unknown keys as supplied. */
public data class CodeKey(
    public val system: String,
    public val version: String,
    public val code: String,
) {
    init {
        require(system.isNotBlank() && version.isNotBlank() && code.isNotBlank())
    }
}
