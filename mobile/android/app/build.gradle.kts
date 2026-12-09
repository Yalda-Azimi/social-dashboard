plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "edu.edubridge.edubridge_mobile"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    defaultConfig {
        // TODO: Specify your own unique Application ID (https://developer.android.com/studio/build/application-id.html).
        applicationId = "edu.edubridge.edubridge_mobile"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        manifestPlaceholders["usesCleartextTraffic"] = "false"
    }

    buildTypes {
        debug {
            manifestPlaceholders["usesCleartextTraffic"] = "true"
            isDebuggable = true
            isMinifyEnabled = false
            isShrinkResources = false
        }
        getByName("profile") {
    manifestPlaceholders["usesCleartextTraffic"] = "true"
    isDebuggable = false
    isMinifyEnabled = true
    isShrinkResources = true
}
        release {
            // Production-safe defaults. Cleartext HTTP is disabled in release.
            manifestPlaceholders["usesCleartextTraffic"] = "false"
            isDebuggable = false
            isMinifyEnabled = true
            isShrinkResources = true
            // TODO: Configure a real release signing config before Play Store/App Store distribution.
            // Debug signing is kept only to allow local `flutter run --release` checks.
            signingConfig = signingConfigs.getByName("debug")
            // ProGuard/R8 rules
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
