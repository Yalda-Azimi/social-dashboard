import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';

class SessionState {
  const SessionState({
    this.checking = true,
    this.user,
    this.locale = 'fa',
    this.font = 'estedad',
    this.error,
    this.busy = false,
    this.expired = false,
  });

  final bool checking;
  final Map<String, dynamic>? user;
  final String locale;
  final String font;
  final String? error;
  final bool busy;
  final bool expired;

  bool get authenticated => user != null;
  String get role => (user?['role'] ?? 'student').toString();
  String get name => (user?['full_name'] ?? 'Guest').toString();
  String get email => (user?['email'] ?? '').toString();

  SessionState copyWith({
    bool? checking,
    Map<String, dynamic>? user,
    String? locale,
    String? font,
    String? error,
    bool clearError = false,
    bool? busy,
    bool? expired,
  }) {
    return SessionState(
      checking: checking ?? this.checking,
      user: user ?? this.user,
      locale: locale ?? this.locale,
      font: font ?? this.font,
      error: clearError ? null : (error ?? this.error),
      busy: busy ?? this.busy,
      expired: expired ?? this.expired,
    );
  }
}

final apiProvider = Provider<ApiClient>((ref) => ApiClient());

final sessionProvider = StateNotifierProvider<SessionController, SessionState>((
  ref,
) {
  final api = ref.watch(apiProvider);
  final controller = SessionController(api);
  api.onUnauthorized = controller.handleUnauthorized;
  ref.onDispose(() => api.onUnauthorized = null);
  controller.bootstrap();
  return controller;
});

class SessionController extends StateNotifier<SessionState> {
  SessionController(this.api) : super(const SessionState());

  final ApiClient api;

  Future<void> bootstrap() async {
    // Validate production configuration early
    if (kReleaseMode && ApiConfig.baseUrl.isEmpty) {
      state = state.copyWith(
        checking: false,
        error: 'API_BASE_URL not configured. Set --dart-define=API_BASE_URL=https://your-api-domain.com/api/v1',
      );
      return;
    }
    await _restorePreferences();
    try {
      await api.autoConfigureBaseUrl();
    } catch (_) {
      // A failed probe must not stop the app from opening.
    }
    await api.restore();
    if (api.token == null) {
      state = state.copyWith(checking: false);
      return;
    }
    try {
      final user = await api.me();
      state = state.copyWith(checking: false, user: user, expired: false);
    } on ApiException catch (error) {
      // Keep a valid refresh token when this was only a network problem.
      if (error.statusCode == 401) {
        await api.clearSession();
      }
      state = state.copyWith(checking: false, error: error.message);
    } catch (error) {
      state = state.copyWith(checking: false, error: '$error');
    }
  }

  Future<void> _restorePreferences() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final savedLocale = prefs.getString('locale');
      if (savedLocale == 'en' || savedLocale == 'fa') {
        state = state.copyWith(locale: savedLocale);
      }
      final savedFont = prefs.getString('font');
      if (savedFont == 'estedad' ||
          savedFont == 'vazirmatn' ||
          savedFont == 'system') {
        state = state.copyWith(font: savedFont);
      }
    } catch (_) {
      // Fall back to the Persian default.
    }
  }

  Future<bool> login(String identifier, String password) async {
    state = state.copyWith(busy: true, clearError: true, expired: false);
    try {
      final data = await api.login(identifier, password);
      final user = Map<String, dynamic>.from(data['user'] as Map);
      state = state.copyWith(
        busy: false,
        checking: false,
        user: user,
        expired: false,
      );
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(busy: false, error: error.message);
      return false;
    } catch (error) {
      state = state.copyWith(busy: false, error: '$error');
      return false;
    }
  }

  /// Redeems an invitation and signs the new student/parent in.
  /// Returns the one-time recovery codes so they can be shown once.
  Future<List<String>?> activate({
    required String code,
    required String username,
    required String fullName,
    required String password,
  }) async {
    state = state.copyWith(busy: true, clearError: true, expired: false);
    try {
      final data = await api.activate(
        code: code,
        username: username,
        fullName: fullName,
        password: password,
        locale: state.locale,
      );
      final user = Map<String, dynamic>.from(data['user'] as Map);
      state = state.copyWith(
        busy: false,
        checking: false,
        user: user,
        expired: false,
      );
      final codes = data['recovery_codes'];
      return codes is List ? codes.map((e) => '$e').toList() : <String>[];
    } on ApiException catch (error) {
      state = state.copyWith(busy: false, error: error.message);
      return null;
    } catch (error) {
      state = state.copyWith(busy: false, error: '$error');
      return null;
    }
  }

  /// Recovers an account with a one-time recovery code.
  Future<bool> recover({
    required String username,
    required String recoveryCode,
    required String newPassword,
  }) async {
    state = state.copyWith(busy: true, clearError: true, expired: false);
    try {
      final data = await api.recover(
        username: username,
        recoveryCode: recoveryCode,
        newPassword: newPassword,
      );
      final user = Map<String, dynamic>.from(data['user'] as Map);
      state = state.copyWith(
        busy: false,
        checking: false,
        user: user,
        expired: false,
      );
      return true;
    } on ApiException catch (error) {
      state = state.copyWith(busy: false, error: error.message);
      return false;
    } catch (error) {
      state = state.copyWith(busy: false, error: '$error');
      return false;
    }
  }

  /// Changes the backend address and clears tokens bound to the old server.
  /// Returns true when the address actually changed.
  Future<bool> switchServer(String raw) async {
    final normalized = ApiConfig.normalize(raw);
    final changed = normalized != ApiConfig.baseUrl;
    await api.updateBaseUrl(normalized);
    if (!changed) return false;
    await api.clearSession();
    state = SessionState(
      checking: false,
      locale: state.locale,
      font: state.font,
    );
    return true;
  }

  void handleUnauthorized() {
    if (!state.authenticated) return;
    state = SessionState(
      checking: false,
      locale: state.locale,
      font: state.font,
      expired: true,
    );
  }

  Future<void> logout() async {
    await api.logout();
    state = SessionState(
      checking: false,
      locale: state.locale,
      font: state.font,
    );
  }

  Future<void> logoutAll() async {
    await api.logoutAll();
    state = SessionState(
      checking: false,
      locale: state.locale,
      font: state.font,
    );
  }

  Future<List<Map<String, dynamic>>> loadSessions() => api.sessions();

  Future<void> revokeSession(String id) async {
    await api.revokeSession(id);
  }

  void setLocale(String locale) {
    if (locale != 'en' && locale != 'fa') return;
    state = state.copyWith(locale: locale);
    _savePreference('locale', locale);
  }

  void setFont(String font) {
    if (font != 'estedad' && font != 'vazirmatn' && font != 'system') return;
    state = state.copyWith(font: font);
    _savePreference('font', font);
  }

  Future<void> _savePreference(String key, String value) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(key, value);
    } catch (_) {
      // The in-memory choice still applies for this session.
    }
  }

  void clearError() {
    state = state.copyWith(clearError: true);
  }
}

class ThemeModeController extends StateNotifier<ThemeMode> {
  ThemeModeController() : super(ThemeMode.light) {
    _load();
  }

  static const _key = 'theme_mode';

  Future<void> _load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(_key);
      final mode = switch (saved) {
        'dark' => ThemeMode.dark,
        'system' => ThemeMode.system,
        'light' => ThemeMode.light,
        _ => null,
      };
      if (mode != null) state = mode;
    } catch (_) {
      // Keep the light default.
    }
  }

  Future<void> setMode(ThemeMode mode) async {
    state = mode;
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_key, switch (mode) {
        ThemeMode.dark => 'dark',
        ThemeMode.system => 'system',
        ThemeMode.light => 'light',
      });
    } catch (_) {
      // The in-memory choice still applies for this session.
    }
  }
}

final themeModeProvider = StateNotifierProvider<ThemeModeController, ThemeMode>(
  (ref) {
    return ThemeModeController();
  },
);
