plugins {
  alias(libs.plugins.android.application)
  alias(libs.plugins.compose.compiler)
  alias(libs.plugins.kotlin.serialization)
  alias(libs.plugins.ksp)
  alias(libs.plugins.room)
  // Reads google-services.json, so the app knows which Firebase project it belongs to.
  alias(libs.plugins.google.services)
}

// The addresses come from the project's .env, by name. The server's secret key is in there too, and must never be in the
// app: anyone can open an app and read what's inside. The publishable key is made to be public.
fun fromEnv(name: String): String {
  val line = rootProject.file("../.env").takeIf { it.exists() }?.readLines()?.find { it.startsWith("$name=") }
    ?: throw GradleException("Add $name to the .env file in the where-was-i folder")
  return line.substringAfter("=").trim().trim('"', '\'').trimEnd('/')
}

android {
  namespace = "com.jagan.wherewasi"
  compileSdk = 36
  defaultConfig {
    applicationId = "com.jagan.wherewasi"
    minSdk = 31
    targetSdk = 36
    versionCode = 1
    versionName = "1.0"
    for (name in listOf("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SERVER_URL")) {
      buildConfigField("String", name, "\"${fromEnv(name)}\"")
    }
  }

  buildTypes {
    release {
      isMinifyEnabled = false
      proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
    }
  }
  compileOptions {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
  }
  buildFeatures {
    compose = true
    aidl = false
    buildConfig = true
    shaders = false
  }

  testOptions {
    unitTests.isIncludeAndroidResources = true
  }

  packaging {
    resources {
      excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
  }
}

// Room writes the shape of the database here, so later versions can upgrade it without losing points.
room {
  schemaDirectory("$projectDir/schemas")
}

dependencies {
  implementation(platform(libs.androidx.compose.bom))
  implementation(libs.androidx.core.ktx)
  implementation(libs.androidx.lifecycle.runtime.ktx)
  implementation(libs.androidx.activity.compose)

  // The screens (Compose)
  implementation(libs.androidx.compose.ui)
  implementation(libs.androidx.compose.ui.tooling.preview)
  implementation(libs.androidx.compose.material3)
  debugImplementation(libs.androidx.compose.ui.tooling)

  implementation(libs.androidx.lifecycle.runtime.compose)

  // The phone's own database (SQLite, through Room)
  implementation(libs.androidx.room.runtime)
  implementation(libs.androidx.room.ktx)
  ksp(libs.androidx.room.compiler)

  // Location
  implementation(libs.play.services.location)
  constraints {
    // The location library brings a very old Fragment, which can break the permission popup.
    implementation(libs.androidx.fragment)
  }

  // Talking to the server
  implementation(libs.okhttp)
  implementation(libs.kotlinx.serialization.json)
  implementation(libs.androidx.lifecycle.viewmodel.ktx)
  implementation(libs.androidx.work.runtime)

  // Messages from the server, delivered by Google (Firebase Cloud Messaging)
  implementation(platform(libs.firebase.bom))
  implementation(libs.firebase.messaging)

  testImplementation(libs.junit)
  testImplementation(libs.okhttp.mockwebserver)
  testImplementation(libs.androidx.work.testing)
  testImplementation(libs.robolectric)
  testImplementation(libs.androidx.test.core)
  testImplementation(libs.kotlinx.coroutines.test)
}
