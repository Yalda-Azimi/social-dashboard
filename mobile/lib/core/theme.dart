import 'package:flutter/material.dart';

/// The EduBridge brand palette: calm blues on a clean white canvas.
class AppColors {
  static const brand = Color(0xFF1565C0);
  static const brandDeep = Color(0xFF0B3D91);
  static const sky = Color(0xFF42A5F5);
  static const canvas = Color(0xFFF3F7FE);
  static const ink = Color(0xFF10233F);
  static const mist = Color(0xFFDCEBFF);

  // Backwards-compatible aliases used by a few older widgets.
  static const evergreen = brand;
  static const clay = sky;
  static const sand = canvas;
}

ThemeData buildTheme(
  Brightness brightness, {
  String? fontFamily = 'Estedad',
}) {
  final dark = brightness == Brightness.dark;
  final scheme = ColorScheme.fromSeed(
    seedColor: AppColors.brand,
    brightness: brightness,
  ).copyWith(
    primary: dark ? const Color(0xFF90C2FF) : AppColors.brand,
    onPrimary: dark ? const Color(0xFF04213F) : Colors.white,
    primaryContainer: dark ? const Color(0xFF173B63) : const Color(0xFFDCEBFF),
    onPrimaryContainer: dark ? const Color(0xFFD8E9FF) : const Color(0xFF0A3A72),
    secondary: dark ? const Color(0xFF8FD0FF) : AppColors.sky,
    onSecondary: dark ? const Color(0xFF03263D) : Colors.white,
    secondaryContainer: dark ? const Color(0xFF12344F) : const Color(0xFFE1F2FF),
    onSecondaryContainer: dark ? const Color(0xFFD5EEFF) : const Color(0xFF063451),
    tertiary: dark ? const Color(0xFF9CC8FF) : const Color(0xFF0D5BA8),
    surface: dark ? const Color(0xFF0E1B2C) : Colors.white,
    onSurface: dark ? const Color(0xFFE8F0FB) : AppColors.ink,
    surfaceContainerLowest: dark ? const Color(0xFF08121F) : Colors.white,
    surfaceContainerLow: dark ? const Color(0xFF101F33) : const Color(0xFFF7FAFF),
    surfaceContainer: dark ? const Color(0xFF13243A) : const Color(0xFFF1F6FD),
    surfaceContainerHigh: dark ? const Color(0xFF182B44) : const Color(0xFFEAF2FC),
    surfaceContainerHighest: dark ? const Color(0xFF1D3350) : const Color(0xFFE2EDFA),
    outline: dark ? const Color(0xFF4C6A8E) : const Color(0xFF7C93AF),
    outlineVariant: dark ? const Color(0xFF243A55) : const Color(0xFFD9E6F5),
    error: dark ? const Color(0xFFFFB4AB) : const Color(0xFFBA1A1A),
    errorContainer: dark ? const Color(0xFF53231F) : const Color(0xFFFFDAD6),
    onErrorContainer: dark ? const Color(0xFFFFDAD6) : const Color(0xFF410002),
  );
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    fontFamily: fontFamily,
    scaffoldBackgroundColor: dark ? const Color(0xFF08111D) : AppColors.canvas,
    visualDensity: VisualDensity.standard,
    splashFactory: InkSparkle.splashFactory,
  );
  final textTheme = base.textTheme.apply(
    bodyColor: dark ? const Color(0xFFE8F0FB) : AppColors.ink,
    displayColor: dark ? const Color(0xFFF4F9FF) : AppColors.ink,
  );
  return base.copyWith(
    textTheme: textTheme.copyWith(
      displaySmall: textTheme.displaySmall?.copyWith(
        fontWeight: FontWeight.w800,
        height: 1.18,
      ),
      headlineMedium: textTheme.headlineMedium?.copyWith(
        fontWeight: FontWeight.w800,
        height: 1.28,
      ),
      headlineSmall: textTheme.headlineSmall?.copyWith(
        fontWeight: FontWeight.w800,
        height: 1.3,
      ),
      titleLarge: textTheme.titleLarge?.copyWith(
        fontWeight: FontWeight.w700,
        height: 1.35,
      ),
      titleMedium: textTheme.titleMedium?.copyWith(
        fontWeight: FontWeight.w700,
        height: 1.4,
      ),
      bodyMedium: textTheme.bodyMedium?.copyWith(height: 1.55),
      bodySmall: textTheme.bodySmall?.copyWith(height: 1.55),
      labelLarge: textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(
      builders: {
        TargetPlatform.android: _SoftPageTransitionsBuilder(),
        TargetPlatform.iOS: _SoftPageTransitionsBuilder(),
        TargetPlatform.linux: _SoftPageTransitionsBuilder(),
        TargetPlatform.macOS: _SoftPageTransitionsBuilder(),
        TargetPlatform.windows: _SoftPageTransitionsBuilder(),
        TargetPlatform.fuchsia: _SoftPageTransitionsBuilder(),
      },
    ),
    appBarTheme: AppBarTheme(
      elevation: 0,
      scrolledUnderElevation: 0,
      backgroundColor: dark ? const Color(0xFF0E1B2C) : Colors.white,
      foregroundColor: dark ? const Color(0xFFE8F0FB) : AppColors.ink,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: dark ? const Color(0xFF0F1E31) : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(22),
        side: BorderSide(
          color: dark ? const Color(0xFF223A56) : const Color(0xFFDCE8F7),
        ),
      ),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: dark ? const Color(0xFF0F1E31) : Colors.white,
      surfaceTintColor: Colors.transparent,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: dark ? const Color(0xFF122237) : const Color(0xFFF7FAFF),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide.none,
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(
          color: dark ? const Color(0xFF2A4564) : const Color(0xFFD7E5F5),
        ),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: BorderSide(color: scheme.primary, width: 1.8),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 17),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 17),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 15),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    chipTheme: base.chipTheme.copyWith(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      side: BorderSide(color: scheme.outlineVariant),
    ),
    navigationBarTheme: NavigationBarThemeData(
      height: 74,
      backgroundColor: dark ? const Color(0xFF0E1B2C) : Colors.white,
      indicatorColor: scheme.primaryContainer,
      labelTextStyle: WidgetStatePropertyAll(
        textTheme.labelSmall?.copyWith(fontWeight: FontWeight.w700),
      ),
    ),
    navigationRailTheme: NavigationRailThemeData(
      backgroundColor: dark ? const Color(0xFF0C1828) : Colors.white,
      indicatorColor: scheme.primaryContainer,
      selectedLabelTextStyle: TextStyle(
        fontWeight: FontWeight.w700,
        color: scheme.primary,
      ),
      unselectedLabelTextStyle: textTheme.labelMedium,
    ),
    dividerTheme: DividerThemeData(
      color: dark ? const Color(0xFF203650) : const Color(0xFFE2ECF8),
      thickness: 1,
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    listTileTheme: ListTileThemeData(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
    ),
  );
}

/// A gentle fade-and-rise transition used for every route. It feels calm on a
/// phone, while still giving clear feedback that a new screen has opened.
class _SoftPageTransitionsBuilder extends PageTransitionsBuilder {
  const _SoftPageTransitionsBuilder();

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) {
    final curved = CurvedAnimation(
      parent: animation,
      curve: Curves.easeOutCubic,
      reverseCurve: Curves.easeInCubic,
    );
    return FadeTransition(
      opacity: curved,
      child: SlideTransition(
        position: Tween<Offset>(
          begin: const Offset(0, 0.035),
          end: Offset.zero,
        ).animate(curved),
        child: child,
      ),
    );
  }
}
