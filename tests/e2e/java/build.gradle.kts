// Generated Java code (tests/e2e/out/java) with the Fory runtime, plus the roundtrip runner.
plugins { application }

repositories { mavenCentral() }

dependencies {
    implementation("org.apache.fory:fory-core:1.7.8") // same release as the fory-compiler pin
}

java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }

sourceSets.main { java.srcDir("../out/java") }

application { mainClass = "e2e.Runner" }
