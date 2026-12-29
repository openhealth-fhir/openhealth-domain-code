plugins {
    alias(libs.plugins.kotlin.jvm)
    `java-library`
    alias(libs.plugins.ktlint)
}

apply(from = "gradle/openhealth-library.gradle.kts")

kotlin {
    val jdkVersion = libs.versions.jdk.get()
    jvmToolchain(jdkVersion.toInt())
    explicitApi()
}

dependencies {
    testImplementation(libs.bundles.kotest)
}

val catalog = layout.buildDirectory.dir("generated/catalog")
val releases =
    providers
        .gradleProperty("loincReleases")
        .orNull
        ?.split(",")
        .orEmpty()
require(releases.all { it.matches(Regex("[0-9]+[.][0-9]+([.][0-9]+)?")) })
val generateCatalog by tasks.registering(Exec::class) {
    inputs.files(fileTree("data"), fileTree("releases"), file("scripts/generate.py"))
    inputs.property("releases", releases)
    releases.forEach { inputs.dir("local-releases/loinc-$it") }
    outputs.dir(catalog)
    commandLine("python3", "-B", "scripts/generate.py", *releases.toTypedArray())
}
kotlin.sourceSets.main { kotlin.srcDir(catalog.map { it.dir("kotlin") }) }
sourceSets.main { resources.srcDir(catalog.map { it.dir("resources") }) }
tasks.compileKotlin { dependsOn(generateCatalog) }
tasks.processResources {
    dependsOn(generateCatalog)
    from("sources") {
        include("*.md")
        into("META-INF")
    }
}
ktlint { filter { exclude { it.file.toPath().startsWith(catalog.get().asFile.toPath()) } } }
sourceSets.main { java.srcDir(catalog.map { it.dir("java") }) }
tasks.compileJava {
    dependsOn(generateCatalog)
    options.encoding = "UTF-8"
    options.isFork = true
    options.forkOptions.memoryMaximumSize = "1400m"
}

tasks.matching { it.name.startsWith("runKtlint") && it.name.endsWith("MainSourceSet") }.configureEach {
    dependsOn(generateCatalog)
}
tasks.test { maxHeapSize = "1400m" }

val testCatalogGenerator by tasks.registering(Exec::class) {
    commandLine("python3", "-B", "-m", "unittest", "discover", "-s", "scripts")
}
tasks.check { dependsOn(testCatalogGenerator) }

if (releases.isNotEmpty()) {
    tasks.jar { archiveClassifier.set("local-licensed") }
}
