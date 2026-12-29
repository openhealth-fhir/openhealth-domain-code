// Managed by openhealth-dev-rules. No adjacent rules checkout required.
import org.gradle.api.artifacts.VersionCatalogsExtension

val versions = extensions.getByType<VersionCatalogsExtension>().named("libs")
group = "us.myong.openhealth"
version = versions.findVersion("openhealth").get().requiredVersion

tasks.withType<Test>().configureEach { useJUnitPlatform() }

val sources = fileTree(projectDir) {
    include("src/*/kotlin/**/*.kt", "client/src/*/kotlin/**/*.kt", "cli/src/*/kotlin/**/*.kt")
    include("adapter-jpa/src/*/kotlin/**/*.kt")
}
val domain = project.name == "openhealth-domain-code"
val namespace = if (domain) "us.myong.openhealth.domain.code" else "us.myong.openhealth.infrastructure"

val checkOpenHealthArchitecture by tasks.registering {
    group = "verification"
    description = "Verify Kotlin package paths and OpenHealth library dependency boundaries."
    inputs.files(sources)
    inputs.property("namespace", namespace)
    doLast {
        val violations = mutableListOf<String>()
        val type = Regex(
            """^(?:@JvmInline )?(?:(?:public|private|internal|sealed|open|abstract|data|enum|annotation|value|fun|expect|actual) )*(?:class|object|interface)\s+\w+""",
        )
        inputs.files.forEach { file ->
            val path = file.relativeTo(rootDir).invariantSeparatorsPath
            val main = path.startsWith("src/main/kotlin/")
            val expected = path.substringAfter("/kotlin/").substringBeforeLast('/', "").replace('/', '.')
            val source = file.readLines()
            if (source.count { type.containsMatchIn(it) } > 1) {
                violations += "$path declares multiple top-level Kotlin types"
            }
            val lines = source.map { it.trim() }
            if ("package $expected" !in lines || (main && expected != namespace && !expected.startsWith("$namespace."))) {
                violations += "$path must match its package path and module namespace"
            }
            if (main && domain && expected.removePrefix("$namespace.") !in setOf("model", "port", "service", "error")) {
                violations += "$path is outside the shared domain layout"
            }
            lines.filter { it.startsWith("import ") }.forEach { line ->
                val target = line.removePrefix("import ").substringBefore(" as ")
                if (target.startsWith("us.myong.openhealth.api.") || target.startsWith("us.myong.openhealth.emr.")) {
                    violations += "$path depends on application code"
                }
                if (main && domain && listOf("kotlin.", "java.", "$namespace.").none { target.startsWith(it) }) {
                    violations += "$path imports a framework or adapter"
                }
                if (main && domain && expected == "$namespace.model" && target.startsWith("$namespace.") &&
                    !target.startsWith("$namespace.model.")) {
                    violations += "$path introduces an outward model dependency"
                }
            }
        }
        check(violations.isEmpty()) { violations.sorted().joinToString("\n") }
    }
}

tasks.named("check") { dependsOn(checkOpenHealthArchitecture) }
