import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

class ApiException implements Exception {
  ApiException(this.message, {this.statusCode});

  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

/// Resolves and remembers the backend address.
///
/// A phone can reach the development API in more than one way:
/// * the computer's Wi-Fi address (same network),
/// * `127.0.0.1` through `adb reverse` while attached by USB,
/// * `10.0.2.2` inside the Android emulator.
///
/// The app probes the saved address first and falls back to the others, so a
/// build is no longer tied to one transport. Users can also change the address
/// from the login screen or Settings without rebuilding.
class ApiConfig {
  static const _prefsKey = 'api_base_url';
  static const _compileTime = String.fromEnvironment('API_BASE_URL');
  static const _lan = String.fromEnvironment(
    'LAN_API_BASE_URL',
    defaultValue: 'http://192.168.1.103:8000/api/v1',
  );

  static String baseUrl = defaultBaseUrl;

  static String get defaultBaseUrl {
    if (_compileTime.isNotEmpty) return normalize(_compileTime);
    // Production/release builds should be configured explicitly via
    // --dart-define=API_BASE_URL=https://api.your-domain.com/api/v1
    if (kReleaseMode) return 'https://api.example.com/api/v1';
    if (defaultTargetPlatform == TargetPlatform.android) {
      // Android emulator fallback; real devices can use saved LAN/USB URL.
      return 'http://10.0.2.2:8000/api/v1';
    }
    return 'http://127.0.0.1:8000/api/v1';
  }

  static String get usbBaseUrl => 'http://127.0.0.1:8000/api/v1';

  static String get lanBaseUrl => normalize(_lan);

  static List<String> get candidates {
    final values = <String>[
      baseUrl,
      if (_compileTime.isNotEmpty) normalize(_compileTime),
      if (!kReleaseMode) lanBaseUrl,
      if (!kReleaseMode) usbBaseUrl,
      if (!kReleaseMode && defaultTargetPlatform == TargetPlatform.android)
        'http://10.0.2.2:8000/api/v1',
      if (!kReleaseMode && defaultTargetPlatform != TargetPlatform.android)
        'http://127.0.0.1:8000/api/v1',
    ];
    final seen = <String>{};
    return [
      for (final value in values)
        if (value.isNotEmpty && seen.add(value)) value,
    ];
  }

  static Future<void> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(_prefsKey);
      if (saved != null && saved.trim().isNotEmpty) {
        baseUrl = normalize(saved);
      }
    } catch (_) {
      // Keep the compile-time/default address.
    }
  }

  static Future<void> save(String url) async {
    baseUrl = normalize(url);
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_prefsKey, baseUrl);
    } catch (_) {
      // The in-memory address still applies for this run.
    }
  }

  /// Accepts `host:port`, a root URL, or a full `/api/v1` URL.
  static String normalize(String raw) {
    var value = raw.trim();
    if (value.isEmpty) return defaultBaseUrl;
    if (!RegExp(r'^https?://', caseSensitive: false).hasMatch(value)) {
      value = 'http://$value';
    }
    value = value.replaceAll(RegExp(r'/+$'), '');
    final uri = Uri.tryParse(value);
    if (uri == null || uri.host.isEmpty) return defaultBaseUrl;
    if (uri.path.isEmpty || uri.path == '/') {
      return '$value/api/v1';
    }
    return value;
  }

  static String rootOf(String url) {
    var root = url.trim().replaceAll(RegExp(r'/+$'), '');
    root = root.replaceFirst(RegExp(r'/api/v1$'), '');
    return root;
  }

  /// Probes the saved address; if it is unreachable, tries every known address
  /// in parallel and returns the first one that answers.
  static Future<String?> discover({
    Duration timeout = const Duration(milliseconds: 1800),
  }) async {
    if (await isReachable(baseUrl, timeout: timeout)) return baseUrl;
    final others = candidates.where((value) => value != baseUrl).toList();
    if (others.isEmpty) return null;
    final results = await Future.wait(
      others.map(
        (value) async =>
            MapEntry(value, await isReachable(value, timeout: timeout)),
      ),
    );
    for (final result in results) {
      if (result.value) return result.key;
    }
    return null;
  }

  static Future<bool> isReachable(
    String url, {
    Duration timeout = const Duration(milliseconds: 1800),
  }) async {
    return await probe(url, timeout: timeout) != null;
  }

  /// Returns the round-trip latency when `/health` answers, otherwise null.
  static Future<Duration?> probe(
    String url, {
    Duration timeout = const Duration(milliseconds: 3000),
  }) async {
    final normalized = normalize(url);
    final dio = Dio(
      BaseOptions(
        connectTimeout: timeout,
        receiveTimeout: timeout,
        sendTimeout: timeout,
        validateStatus: (status) => status != null && status < 500,
      ),
    );
    final stopwatch = Stopwatch()..start();
    try {
      final response = await dio.get<dynamic>('${rootOf(normalized)}/health');
      stopwatch.stop();
      if (response.statusCode == 200) return stopwatch.elapsed;
      return null;
    } catch (_) {
      return null;
    } finally {
      dio.close(force: true);
    }
  }
}

class ApiClient {
  ApiClient({Dio? dio, FlutterSecureStorage? storage, String? baseUrl})
    : _storage = storage ?? const FlutterSecureStorage(),
      _dio =
          dio ??
          Dio(
            BaseOptions(
              baseUrl: baseUrl ?? ApiConfig.baseUrl,
              connectTimeout: const Duration(seconds: 10),
              receiveTimeout: const Duration(seconds: 20),
              headers: {'Content-Type': 'application/json'},
            ),
          ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (token != null) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
        onError: (error, handler) async {
          if (!_shouldRefresh(error)) {
            handler.next(error);
            return;
          }
          if (await _refreshTokens()) {
            final request = error.requestOptions;
            request.extra['retried'] = true;
            request.headers['Authorization'] = 'Bearer $token';
            try {
              handler.resolve(await _dio.fetch<dynamic>(request));
              return;
            } on DioException catch (retryError) {
              handler.next(retryError);
              return;
            }
          }
          await clearSession();
          onUnauthorized?.call();
          handler.next(error);
        },
      ),
    );
  }

  final Dio _dio;
  final FlutterSecureStorage _storage;
  String? token;
  String? refreshToken;
  Future<bool>? _refreshing;

  /// Called when the refresh token is no longer valid, so the UI can return to
  /// the login screen instead of showing repeated "unauthorised" errors.
  void Function()? onUnauthorized;

  static const _accessKey = 'edubridge_access_token';
  static const _refreshKey = 'edubridge_refresh_token';

  static String get apiBaseUrl => ApiConfig.baseUrl;

  String get baseUrl => _dio.options.baseUrl;

  Future<void> updateBaseUrl(String raw, {bool persist = true}) async {
    final normalized = ApiConfig.normalize(raw);
    _dio.options.baseUrl = normalized;
    ApiConfig.baseUrl = normalized;
    if (persist) await ApiConfig.save(normalized);
  }

  /// Finds the best reachable address before restoring a session.
  Future<String?> autoConfigureBaseUrl() async {
    // In release mode, require explicit configuration via --dart-define
    if (kReleaseMode && ApiConfig.baseUrl.isEmpty) {
      throw StateError('API_BASE_URL must be set via --dart-define in release mode');
    }
    final reachable = await ApiConfig.discover();
    if (reachable == null) return null;
    await updateBaseUrl(reachable);
    return reachable;
  }

  Future<void> restore() async {
    token = await _safeRead(_accessKey);
    refreshToken = await _safeRead(_refreshKey);
  }

  Future<String?> _safeRead(String key) async {
    try {
      return await _storage.read(key: key);
    } catch (_) {
      return null;
    }
  }

  Future<void> _safeWrite(String key, String? value) async {
    try {
      if (value == null) {
        await _storage.delete(key: key);
      } else {
        await _storage.write(key: key, value: value);
      }
    } catch (_) {
      // Keep the in-memory session when no system keyring is available.
    }
  }

  bool _shouldRefresh(DioException error) {
    if (error.response?.statusCode != 401) return false;
    if (refreshToken == null) return false;
    if (error.requestOptions.extra['retried'] == true) return false;
    final path = error.requestOptions.path;
    return !path.contains('/auth/login') &&
        !path.contains('/auth/activate') &&
        !path.contains('/auth/recover') &&
        !path.contains('/auth/refresh');
  }

  Future<bool> _refreshTokens() async {
    if (refreshToken == null) return false;
    final existing = _refreshing;
    if (existing != null) return existing;
    final future = _performRefresh();
    _refreshing = future;
    try {
      return await future;
    } finally {
      _refreshing = null;
    }
  }

  Future<bool> _performRefresh() async {
    final refresh = refreshToken;
    if (refresh == null) return false;
    final dio = Dio(
      BaseOptions(
        baseUrl: _dio.options.baseUrl,
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 12),
        headers: {'Content-Type': 'application/json'},
      ),
    );
    try {
      final response = await dio.post<dynamic>(
        '/auth/refresh',
        data: {'refresh_token': refresh},
      );
      final data = _map(response.data);
      final newToken = data['access_token'] as String?;
      final newRefresh = data['refresh_token'] as String?;
      if (newToken == null || newRefresh == null) return false;
      token = newToken;
      refreshToken = newRefresh;
      await _safeWrite(_accessKey, token);
      await _safeWrite(_refreshKey, refreshToken);
      return true;
    } catch (_) {
      return false;
    } finally {
      dio.close(force: true);
    }
  }

  Future<Map<String, dynamic>> login(String identifier, String password) async {
    final value = identifier.trim();
    try {
      final response = await _dio.post(
        '/auth/login',
        data: {
          // Usernames are the primary identifier; emails remain accepted for
          // legacy accounts.
          if (value.contains('@')) 'email': value else 'username': value.toLowerCase(),
          'password': password,
        },
      );
      final data = _map(response.data);
      token = data['access_token'] as String?;
      refreshToken = data['refresh_token'] as String?;
      await _safeWrite(_accessKey, token);
      await _safeWrite(_refreshKey, refreshToken);
      return data;
    } on DioException catch (error) {
      throw _asApiException(error);
    }
  }

  /// Redeems an invitation code and creates a student or parent account.
  Future<Map<String, dynamic>> activate({
    required String code,
    required String username,
    required String fullName,
    required String password,
    String locale = 'fa',
  }) async {
    try {
      final response = await _dio.post(
        '/auth/activate',
        data: {
          'code': code.trim(),
          'username': username.trim().toLowerCase(),
          'full_name': fullName.trim(),
          'password': password,
          'locale': locale,
        },
      );
      final data = _map(response.data);
      token = data['access_token'] as String?;
      refreshToken = data['refresh_token'] as String?;
      await _safeWrite(_accessKey, token);
      await _safeWrite(_refreshKey, refreshToken);
      return data;
    } on DioException catch (error) {
      throw _asApiException(error);
    }
  }

  /// Uses a one-time recovery code to regain access to an account.
  Future<Map<String, dynamic>> recover({
    required String username,
    required String recoveryCode,
    required String newPassword,
  }) async {
    try {
      final response = await _dio.post(
        '/auth/recover',
        data: {
          'username': username.trim().toLowerCase(),
          'recovery_code': recoveryCode.trim(),
          'new_password': newPassword,
        },
      );
      final data = _map(response.data);
      token = data['access_token'] as String?;
      refreshToken = data['refresh_token'] as String?;
      await _safeWrite(_accessKey, token);
      await _safeWrite(_refreshKey, refreshToken);
      return data;
    } on DioException catch (error) {
      throw _asApiException(error);
    }
  }

  Future<List<Map<String, dynamic>>> sessions() async {
    final data = _map(await get('/auth/sessions'));
    final items = (data['items'] as List?) ?? const [];
    return [
      for (final item in items)
        if (item is Map) Map<String, dynamic>.from(item),
    ];
  }

  Future<void> revokeSession(String sessionId) async {
    await delete('/auth/sessions/$sessionId');
  }

  Future<void> logout() async {
    final storedRefresh = refreshToken;
    try {
      if (storedRefresh != null) {
        await _dio.post('/auth/logout', data: {'refresh_token': storedRefresh});
      }
    } catch (_) {
      // Local session still ends when the network is unavailable.
    }
    await clearSession();
  }

  /// Revokes every session/device for this account.
  Future<void> logoutAll() async {
    try {
      await _dio.post(
        '/auth/logout',
        data: {'refresh_token': refreshToken, 'all_sessions': true},
      );
    } catch (_) {
      // Local session still ends when the network is unavailable.
    }
    await clearSession();
  }

  Future<void> clearSession() async {
    token = null;
    refreshToken = null;
    await _safeWrite(_accessKey, null);
    await _safeWrite(_refreshKey, null);
  }

  Future<Map<String, dynamic>> me() async {
    try {
      return _map((await _dio.get('/auth/me')).data);
    } on DioException catch (error) {
      throw _asApiException(error);
    }
  }

  Future<dynamic> get(String path, {Map<String, dynamic>? query}) async {
    return _request(() => _dio.get(path, queryParameters: query));
  }

  Future<dynamic> post(String path, {Object? data}) async {
    return _request(() => _dio.post(path, data: data));
  }

  Future<dynamic> patch(String path, {Object? data}) async {
    return _request(() => _dio.patch(path, data: data));
  }

  Future<dynamic> put(String path, {Object? data}) async {
    return _request(() => _dio.put(path, data: data));
  }

  Future<dynamic> delete(String path) async {
    return _request(() => _dio.delete(path));
  }

  Future<dynamic> _request(Future<Response<dynamic>> Function() call) async {
    try {
      return (await call()).data;
    } on DioException catch (error) {
      if (error.response?.statusCode == 401) {
        await clearSession();
      }
      throw _asApiException(error);
    }
  }

  ApiException _asApiException(DioException error) {
    final data = error.response?.data;
    return ApiException(
      _errorMessage(data) ??
          (error.type == DioExceptionType.connectionError
              ? 'Cannot reach the server at ${ApiClient.apiBaseUrl}. Check Wi-Fi/USB or change the server address in Settings.'
              : error.type == DioExceptionType.connectionTimeout ||
                    error.type == DioExceptionType.receiveTimeout ||
                    error.type == DioExceptionType.sendTimeout
              ? 'The server took too long to answer. Check the server address (${ApiClient.apiBaseUrl}) and connectivity.'
              : 'The request failed. Please try again.'),
      statusCode: error.response?.statusCode,
    );
  }

  String? _errorMessage(dynamic data) {
    if (data is! Map) return null;
    final error = data['error'];
    if (error is Map && error['message'] is String) {
      return error['message'] as String;
    }
    if (error is String) return error;
    return null;
  }
}

Map<String, dynamic> _map(dynamic value) {
  if (value is Map<String, dynamic>) return value;
  if (value is Map) return Map<String, dynamic>.from(value);
  return <String, dynamic>{};
}
