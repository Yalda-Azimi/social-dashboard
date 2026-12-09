import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:intl/intl.dart' hide TextDirection;

import 'core/api.dart';
import 'core/router.dart';
import 'core/session.dart';
import 'core/theme.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initializeDateFormatting();
  await ApiConfig.load();
  runApp(const ProviderScope(child: EduBridgeApp()));
}

class EduBridgeApp extends ConsumerWidget {
  const EduBridgeApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final router = ref.watch(routerProvider);
    final session = ref.watch(sessionProvider);
    final themeMode = ref.watch(themeModeProvider);
    final locale = Locale(session.locale == 'fa' ? 'fa' : 'en');
    final fontFamily = switch (session.font) {
      'vazirmatn' => 'Vazirmatn',
      'system' => null,
      _ => 'Estedad',
    };
    Intl.defaultLocale = locale.languageCode;
    return MaterialApp.router(
      title: 'Education',
      debugShowCheckedModeBanner: false,
      routerConfig: router,
      theme: buildTheme(Brightness.light, fontFamily: fontFamily),
      darkTheme: buildTheme(Brightness.dark, fontFamily: fontFamily),
      themeMode: themeMode,
      locale: locale,
      supportedLocales: const [Locale('en'), Locale('fa')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      builder: (context, child) {
        return Directionality(
          textDirection: locale.languageCode == 'fa' ? TextDirection.rtl : TextDirection.ltr,
          child: child ?? const SizedBox.shrink(),
        );
      },
    );
  }
}
