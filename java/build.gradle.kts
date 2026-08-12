plugins {
    java
}

// 21은 LTS다. record는 16부터 있으니 그보다 낮춰도 돌지만, 낮출 이유가 없다.
java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(21)
    }
}

repositories {
    mavenCentral()
}

// 런타임 의존성은 없다. CSV 스키마가 단순해서 직접 읽는 편이 라이브러리를
// 하나 고르고 그 선택을 설명하는 것보다 싸다. JUnit만 시험에 쓴다.
dependencies {
    testImplementation(platform("org.junit:junit-bom:5.10.2"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "skipped", "failed")
    }
}
