plugins {
    java
    application
}

application {
    mainClass = "ledger.Main"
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
// 하나 고르고 그 선택을 설명하는 것보다 싸다.
//
// JSON은 시험에서만 쓴다. 계약의 기대값을 파일에서 읽어야 그 파일이 계약 노릇을
// 하기 때문이다. 시험이 값을 따로 베껴 적으면 계약이 바뀌어도 시험은 초록불이다.
// 본문이 상품 마스터를 읽어야 할 때가 오면 그때 다시 정한다.
dependencies {
    testImplementation(platform("org.junit:junit-bom:5.10.2"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testImplementation("com.fasterxml.jackson.core:jackson-databind:2.17.2")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")
}

tasks.test {
    useJUnitPlatform()
    testLogging {
        events("passed", "skipped", "failed")
    }
}

// 파이썬 쪽 `python -m src.contract verify`와 짝이다. 둘 다 CI에서 돈다.
// 계약을 어긴 판은 나머지 한 판을 검사할 수 없다.
tasks.register<JavaExec>("verifyContract") {
    group = "verification"
    description = "이 판이 계약을 지키는지 본다"
    mainClass = "ledger.Main"
    classpath = sourceSets["main"].runtimeClasspath
    args("verify")
}
