// Generated Kotlin code (tests/e2e/out/kotlin) with the Fory runtime, plus the roundtrip runner.
plugins {
    application
    kotlin("jvm") version "2.3.20"
    id("com.google.devtools.ksp") version "2.3.8"
}

repositories { mavenCentral() }

dependencies {
    // Same release as the fory-compiler pin.
    implementation("org.apache.fory:fory-kotlin:1.7.8")
    ksp("org.apache.fory:fory-kotlin-ksp:1.7.8")
}

kotlin {
    jvmToolchain(21)
    sourceSets.main { kotlin.srcDir("../out/kotlin") }
}

application { mainClass = "e2e.RunnerKt" }
