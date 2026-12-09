import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../ui/appointments_page.dart';
import '../ui/availability_page.dart';
import '../ui/chat_page.dart';
import '../ui/contacts_page.dart';
import '../ui/dashboard_page.dart';
import '../ui/login_page.dart';
import '../ui/notifications_page.dart';
import '../ui/people_page.dart';
import '../ui/register_page.dart';
import '../ui/reports_page.dart';
import '../ui/settings_page.dart';
import '../ui/shell.dart';
import '../ui/widgets.dart';

final routerProvider = Provider<GoRouter>((ref) {
  final refresh = _SessionRefresh();
  ref.listen(sessionProvider, (previous, next) => refresh.notify());
  ref.onDispose(refresh.dispose);

  return GoRouter(
    initialLocation: '/splash',
    refreshListenable: refresh,
    redirect: (context, state) {
      final session = ref.read(sessionProvider);
      final location = state.matchedLocation;
      if (session.checking) {
        return location == '/splash' ? null : '/splash';
      }
      if (!session.authenticated) {
        return location == '/login' || location == '/register'
            ? null
            : '/login';
      }
      if (location == '/login' ||
          location == '/register' ||
          location == '/splash') {
        return '/dashboard';
      }
      return null;
    },
    routes: [
      GoRoute(path: '/splash', builder: (context, state) => const _SplashPage()),
      GoRoute(path: '/login', builder: (context, state) => const LoginPage()),
      GoRoute(path: '/register', builder: (context, state) => const RegisterPage()),
      ShellRoute(
        builder: (context, state, child) => AppShell(child: child),
        routes: [
          GoRoute(path: '/dashboard', builder: (context, state) => const DashboardPage()),
          GoRoute(path: '/appointments', builder: (context, state) => const AppointmentsPage()),
          GoRoute(path: '/availability', builder: (context, state) => const AvailabilityPage()),
          GoRoute(path: '/reports', builder: (context, state) => const ReportsPage()),
          GoRoute(path: '/people', builder: (context, state) => const PeoplePage()),
          GoRoute(path: '/contacts', builder: (context, state) => const ContactsPage()),
          GoRoute(path: '/chat', builder: (context, state) => const ChatPage()),
          GoRoute(path: '/notifications', builder: (context, state) => const NotificationsPage()),
          GoRoute(path: '/settings', builder: (context, state) => const SettingsPage()),
        ],
      ),
    ],
    errorBuilder: (context, state) => Scaffold(
      body: Center(
        child: EmptyState(
          title: 'Page not found',
          body: state.uri.toString(),
          icon: Icons.explore_off_outlined,
          action: FilledButton(onPressed: () => context.go('/dashboard'), child: const Text('Go to dashboard')),
        ),
      ),
    ),
  );
});

class _SessionRefresh extends ChangeNotifier {
  void notify() => notifyListeners();
}

class _SplashPage extends StatelessWidget {
  const _SplashPage();

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      body: DecoratedBox(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            colors: [AppColors.brandDeep, AppColors.brand, AppColors.sky],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
        ),
        child: Center(
          child: FadeSlideIn(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const GradientMark(size: 68),
                const SizedBox(height: 20),
                Text(
                  context.tr('appName'),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 25,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 8),
                Text(
                  context.tr('tagline'),
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.75),
                  ),
                ),
                const SizedBox(height: 28),
                SizedBox(
                  width: 26,
                  height: 26,
                  child: CircularProgressIndicator(
                    strokeWidth: 2.4,
                    color: scheme.onPrimary,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
