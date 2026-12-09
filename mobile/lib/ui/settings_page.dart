import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'server_settings.dart';
import 'widgets.dart';

class SettingsPage extends ConsumerStatefulWidget {
  const SettingsPage({super.key});

  @override
  ConsumerState<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends ConsumerState<SettingsPage> {
  late Future<Map<String, dynamic>> _preferences;
  late Future<List<Map<String, dynamic>>> _sessions;
  Map<String, dynamic>? _platform;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _preferences = _loadPreferences();
    _sessions = ref.read(sessionProvider.notifier).loadSessions();
    _loadPlatform();
  }

  Future<void> _revokeSession(String id) async {
    try {
      await ref.read(sessionProvider.notifier).revokeSession(id);
      if (!mounted) return;
      setState(
        () => _sessions = ref.read(sessionProvider.notifier).loadSessions(),
      );
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  Future<void> _signOutEverywhere() async {
    await ref.read(sessionProvider.notifier).logoutAll();
  }

  Future<Map<String, dynamic>> _loadPreferences() async {
    return asMap(
      await ref.read(apiProvider).get('/users/me/notification-preferences'),
    );
  }

  Future<void> _loadPlatform() async {
    if (ref.read(sessionProvider).role != 'admin') return;
    try {
      final data = asMap(await ref.read(apiProvider).get('/settings'));
      if (mounted) setState(() => _platform = data);
    } on ApiException {
      // The account may not be an administrator in a stale session.
    }
  }

  Future<void> _changeLocale(String locale) async {
    ref.read(sessionProvider.notifier).setLocale(locale);
    try {
      await ref.read(apiProvider).patch('/users/me', data: {'locale': locale});
    } catch (_) {
      // Localization still applies for the current session.
    }
  }

  Future<void> _savePreference(String key, bool value) async {
    setState(() => _busy = true);
    try {
      await ref
          .read(apiProvider)
          .patch('/users/me/notification-preferences', data: {key: value});
      _preferences = _loadPreferences();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error.message)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _savePlatform(Map<String, dynamic> values) async {
    setState(() => _busy = true);
    try {
      final updated = asMap(
        await ref.read(apiProvider).patch('/settings', data: values),
      );
      if (!mounted) return;
      setState(() => _platform = updated);
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(context.tr('save'))));
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(error.message)));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    final themeMode = ref.watch(themeModeProvider);
    final role = session.role;
    return PageFrame(
      title: context.tr('settings'),
      subtitle: context.tr('settingsSubtitle'),
      child: Column(
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      AvatarCircle(name: session.name, size: 52),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              session.name,
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            Text(
                              session.email,
                              style: TextStyle(
                                color: Theme.of(
                                  context,
                                ).colorScheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ),
                      ),
                      Chip(label: Text(roleLabel(context, role).toUpperCase())),
                    ],
                  ),
                  const Divider(height: 32),
                  SectionHeader(context.tr('appearance')),
                  SegmentedButton<ThemeMode>(
                    segments: [
                      ButtonSegment(
                        value: ThemeMode.light,
                        icon: Icon(Icons.light_mode_outlined),
                        label: Text(context.tr('light')),
                      ),
                      ButtonSegment(
                        value: ThemeMode.dark,
                        icon: Icon(Icons.dark_mode_outlined),
                        label: Text(context.tr('dark')),
                      ),
                      ButtonSegment(
                        value: ThemeMode.system,
                        icon: Icon(Icons.brightness_auto_outlined),
                        label: Text(context.tr('system')),
                      ),
                    ],
                    selected: {themeMode},
                    onSelectionChanged: (values) => ref
                        .read(themeModeProvider.notifier)
                        .setMode(values.first),
                  ),
                  const SizedBox(height: 22),
                  SectionHeader(context.tr('language')),
                  SegmentedButton<String>(
                    segments: [
                      ButtonSegment(
                        value: 'en',
                        label: Text(context.tr('english')),
                      ),
                      ButtonSegment(
                        value: 'fa',
                        label: Text(context.tr('persian')),
                      ),
                    ],
                    selected: {session.locale},
                    onSelectionChanged: (values) => _changeLocale(values.first),
                  ),
                  const SizedBox(height: 22),
                  SectionHeader(context.tr('font')),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final option in <(String, String)>[
                        ('estedad', context.tr('fontEstedad')),
                        ('vazirmatn', context.tr('fontVazirmatn')),
                        ('system', context.tr('fontSystem')),
                      ])
                        ChoiceChip(
                          showCheckmark: false,
                          selected: session.font == option.$1,
                          onSelected: (_) => ref
                              .read(sessionProvider.notifier)
                              .setFont(option.$1),
                          label: Text(
                            option.$2,
                            style: TextStyle(
                              fontFamily: option.$1 == 'system'
                                  ? null
                                  : option.$1 == 'estedad'
                                  ? 'Estedad'
                                  : 'Vazirmatn',
                            ),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(
                    context.tr('fontHint'),
                    style: TextStyle(
                      fontSize: 12,
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SectionHeader(context.tr('notificationPreferences')),
                  FutureBuilder<Map<String, dynamic>>(
                    future: _preferences,
                    builder: (context, snapshot) {
                      if (snapshot.connectionState == ConnectionState.waiting) {
                        return const LoadingView();
                      }
                      if (snapshot.hasError) {
                        return ErrorView(
                          message: '${snapshot.error}',
                          onRetry: () =>
                              setState(() => _preferences = _loadPreferences()),
                        );
                      }
                      final prefs = snapshot.data ?? const {};
                      final entries = <(String, String)>[
                        ('in_app_enabled', context.tr('prefInApp')),
                        ('appointment_updates', context.tr('prefAppointments')),
                        ('report_updates', context.tr('prefReports')),
                        ('parent_requests', context.tr('prefParents')),
                        ('email_updates', context.tr('prefEmail')),
                      ];
                      return Column(
                        children: [
                          for (final entry in entries)
                            SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              title: Text(entry.$2),
                              value: prefs[entry.$1] == true,
                              onChanged: _busy
                                  ? null
                                  : (value) => _savePreference(entry.$1, value),
                            ),
                        ],
                      );
                    },
                  ),
                ],
              ),
            ),
          ),
          if (role == 'admin') ...[
            const SizedBox(height: 14),
            _PlatformSettings(
              platform: _platform,
              busy: _busy,
              onSave: _savePlatform,
            ),
          ],
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SectionHeader(context.tr('serverSettings')),
                  ServerSettingsPanel(),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SectionHeader(context.tr('sessionSection')),
                  Text(
                    'API: ${ApiClient.apiBaseUrl}',
                    style: TextStyle(
                      fontSize: 12,
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 14),
                  FutureBuilder<List<Map<String, dynamic>>>(
                    future: _sessions,
                    builder: (context, snapshot) {
                      final items = snapshot.data ?? const [];
                      if (snapshot.connectionState == ConnectionState.waiting) {
                        return const Padding(
                          padding: EdgeInsets.symmetric(vertical: 8),
                          child: LinearProgressIndicator(minHeight: 2),
                        );
                      }
                      if (items.isEmpty) return const SizedBox.shrink();
                      return Column(
                        children: [
                          for (final item in items.take(5))
                            ListTile(
                              contentPadding: EdgeInsets.zero,
                              leading: Icon(
                                item['current'] == true
                                    ? Icons.phone_android_rounded
                                    : Icons.devices_other_rounded,
                              ),
                              title: Text(
                                (item['user_agent'] ?? 'Device').toString().split(' ').take(4).join(' '),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              subtitle: Text(
                                item['current'] == true
                                    ? context.tr('thisDevice')
                                    : (item['ip_address'] ?? '').toString(),
                              ),
                              trailing: item['current'] == true
                                  ? null
                                  : IconButton(
                                      tooltip: context.tr('revoke'),
                                      onPressed: () => _revokeSession('${item['id']}'),
                                      icon: const Icon(Icons.close_rounded),
                                    ),
                            ),
                        ],
                      );
                    },
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 10,
                    runSpacing: 10,
                    children: [
                      OutlinedButton.icon(
                        onPressed: () =>
                            ref.read(sessionProvider.notifier).logout(),
                        icon: const Icon(Icons.logout_rounded),
                        label: Text(context.tr('signOut')),
                      ),
                      TextButton.icon(
                        onPressed: _signOutEverywhere,
                        icon: const Icon(Icons.security_rounded),
                        label: Text(context.tr('signOutAll')),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PlatformSettings extends StatefulWidget {
  const _PlatformSettings({
    required this.platform,
    required this.busy,
    required this.onSave,
  });

  final Map<String, dynamic>? platform;
  final bool busy;
  final ValueChanged<Map<String, dynamic>> onSave;

  @override
  State<_PlatformSettings> createState() => _PlatformSettingsState();
}

class _PlatformSettingsState extends State<_PlatformSettings> {
  final _name = TextEditingController();
  final _timezone = TextEditingController();
  final _lead = TextEditingController();
  final _cutoff = TextEditingController();
  int _weekStart = 6;
  bool _parentNotes = false;
  bool _parentSubjects = true;
  bool _sameDayEdit = true;
  bool _allowReschedule = true;
  bool _initialised = false;

  @override
  void didUpdateWidget(covariant _PlatformSettings oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_initialised && widget.platform != null) {
      final platform = widget.platform!;
      _name.text = platform['platform_name']?.toString() ?? 'EduBridge';
      _timezone.text =
          platform['reporting_timezone']?.toString() ?? 'Asia/Tehran';
      _lead.text = '${asInt(platform['minimum_booking_lead_minutes'], 30)}';
      _cutoff.text = '${asInt(platform['student_cancel_cutoff_hours'], 12)}';
      _weekStart = asInt(platform['week_start_day'], 6);
      _parentNotes = platform['parent_can_view_notes'] == true;
      _parentSubjects = platform['parent_can_view_subjects'] != false;
      _sameDayEdit = platform['report_edit_same_day_only'] != false;
      _allowReschedule = platform['allow_student_reschedule'] != false;
      _initialised = true;
    }
  }

  @override
  void dispose() {
    _name.dispose();
    _timezone.dispose();
    _lead.dispose();
    _cutoff.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (widget.platform == null) {
      return const Card(
        child: Padding(padding: EdgeInsets.all(22), child: LoadingView()),
      );
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionHeader(context.tr('platformSettingsAdmin')),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _name,
                    decoration: InputDecoration(
                      labelText: context.tr('platformName'),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextField(
                    controller: _timezone,
                    decoration: InputDecoration(
                      labelText: context.tr('reportingTimezone'),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: DropdownButtonFormField<int>(
                    initialValue: _weekStart,
                    decoration: InputDecoration(
                      labelText: context.tr('weekStartsOn'),
                    ),
                    items: [
                      DropdownMenuItem(
                        value: 0,
                        child: Text(context.tr('monday')),
                      ),
                      DropdownMenuItem(
                        value: 1,
                        child: Text(context.tr('tuesday')),
                      ),
                      DropdownMenuItem(
                        value: 2,
                        child: Text(context.tr('wednesday')),
                      ),
                      DropdownMenuItem(
                        value: 3,
                        child: Text(context.tr('thursday')),
                      ),
                      DropdownMenuItem(
                        value: 4,
                        child: Text(context.tr('friday')),
                      ),
                      DropdownMenuItem(
                        value: 5,
                        child: Text(context.tr('saturday')),
                      ),
                      DropdownMenuItem(
                        value: 6,
                        child: Text(context.tr('sunday')),
                      ),
                    ],
                    onChanged: (value) =>
                        setState(() => _weekStart = value ?? 6),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextField(
                    controller: _lead,
                    keyboardType: TextInputType.number,
                    decoration: InputDecoration(
                      labelText: context.tr('bookingLead'),
                    ),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextField(
                    controller: _cutoff,
                    keyboardType: TextInputType.number,
                    decoration: InputDecoration(
                      labelText: context.tr('cancelCutoff'),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(context.tr('parentsViewNotes')),
              value: _parentNotes,
              onChanged: (value) => setState(() => _parentNotes = value),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(context.tr('parentsViewSubjects')),
              value: _parentSubjects,
              onChanged: (value) => setState(() => _parentSubjects = value),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(context.tr('sameDayOnly')),
              value: _sameDayEdit,
              onChanged: (value) => setState(() => _sameDayEdit = value),
            ),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(context.tr('allowReschedule')),
              value: _allowReschedule,
              onChanged: (value) => setState(() => _allowReschedule = value),
            ),
            const SizedBox(height: 10),
            FilledButton.icon(
              onPressed: widget.busy
                  ? null
                  : () => widget.onSave({
                      'platform_name': _name.text.trim(),
                      'reporting_timezone': _timezone.text.trim(),
                      'week_start_day': _weekStart,
                      'minimum_booking_lead_minutes':
                          int.tryParse(_lead.text) ?? 30,
                      'student_cancel_cutoff_hours':
                          int.tryParse(_cutoff.text) ?? 12,
                      'parent_can_view_notes': _parentNotes,
                      'parent_can_view_subjects': _parentSubjects,
                      'report_edit_same_day_only': _sameDayEdit,
                      'allow_student_reschedule': _allowReschedule,
                    }),
              icon: const Icon(Icons.save_outlined),
              label: Text(context.tr('savePlatformSettings')),
            ),
          ],
        ),
      ),
    );
  }
}
