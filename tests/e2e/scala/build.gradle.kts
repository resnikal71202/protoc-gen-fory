// Generated Scala code (tests/e2e/out/scala) with the Fory runtime, plus the roundtrip runner.
plugins {
    application
    scala
}

repositories { mavenCentral() }

dependencies {
    implementation("org.scala-lang:scala3-library_3:3.3.8")
    implementation("org.apache.fory:fory-scala_3:1.7.8") // same release as the fory-compiler pin
}

java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }

sourceSets.main { scala.srcDir("../out/scala") }

application { mainClass = "e2e.Runner" }
