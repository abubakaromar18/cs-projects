// Pure Kotlin/JVM module: domain models, validation, analytics and CSV.
// No Android dependencies, so `./gradlew :core:test` runs in seconds.
plugins {
    alias(libs.plugins.kotlin.jvm)
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    api(libs.kotlinx.coroutines.core)
    testImplementation(libs.junit)
}
