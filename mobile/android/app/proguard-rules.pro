# Flutter/Dart specific rules
-keep class io.flutter.app.** { *; }
-keep class io.flutter.plugin.**  { *; }
-keep class io.flutter.util.**  { *; }
-keep class io.flutter.view.**  { *; }
-keep class io.flutter.embedding.** { *; }
-keep class io.flutter.embedding.engine.** { *; }

# Keep Dart generated code
-keep class io.flutter.dart.** { *; }

# OkHttp/Dio networking
-keep class okhttp3.** { *; }
-keep class okio.** { *; }
-keep class javax.annotation.** { *; }

# Kotlin coroutines
-keep class kotlinx.coroutines.** { *; }

# Keep annotations
-keepattributes *Annotation*
-keepattributes Signature
-keepattributes InnerClasses
-keepattributes EnclosingMethod

# Keep native methods
-keepclasseswithmembernames class * {
    native <methods>;
}

# Prevent obfuscation of model classes (if using json_serializable)
-keep class * {
    @com.google.gson.annotations.* *;
}

# Platform channels
-keep class io.flutter.plugin.platform.** { *; }
-keep class io.flutter.plugins.** { *; }

# Firebase (if used)
-keep class com.google.firebase.** { *; }

# Keep our app classes
-keep class edu.edubridge.edubridge_mobile.** { *; }

# R8 full mode compatibility
-keepclassmembers class * {
    @io.flutter.embedding.engine.dart.** *;
}
