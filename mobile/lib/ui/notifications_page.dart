import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api.dart';
import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class NotificationsPage extends ConsumerStatefulWidget {
  const NotificationsPage({super.key});

  @override
  ConsumerState<NotificationsPage> createState() => _NotificationsPageState();
}

class _NotificationsPageState extends ConsumerState<NotificationsPage> {
  late Future<Map<String, dynamic>> _future;
  bool _unreadOnly = false;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<Map<String, dynamic>> _load() async {
    return asMap(await ref.read(apiProvider).get('/notifications', query: {
      'page_size': 100,
      'unread_only': _unreadOnly,
    }));
  }

  void _reload() => setState(() => _future = _load());

  Future<void> _markRead(String id) async {
    try {
      await ref.read(apiProvider).post('/notifications/$id/read');
      _reload();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  Future<void> _markAll() async {
    try {
      await ref.read(apiProvider).post('/notifications/read-all');
      _reload();
    } on ApiException catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return PageFrame(
      title: context.tr('notifications'),
      subtitle: context.tr('notificationsSubtitle'),
      action: IconButton.filledTonal(onPressed: _reload, icon: const Icon(Icons.refresh_rounded)),
      child: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const LoadingView();
          if (snapshot.hasError) return ErrorView(message: '${snapshot.error}', onRetry: _reload);
          final data = snapshot.data ?? const {};
          final items = asListOfMaps(data['items']);
          final unread = asInt(data['unread_count']);
          if (items.isEmpty) {
            return EmptyState(
              title: context.tr('allCaughtUp'),
              body: context.tr('noData'),
              icon: Icons.notifications_none_rounded,
            );
          }
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Text(
                    unread == 0
                        ? context.tr('allRead')
                        : context.trp('unread', {'count': '$unread'}),
                    style: TextStyle(
                      color: Theme.of(context).colorScheme.onSurfaceVariant,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const Spacer(),
                  FilterChip(
                    label: Text(context.tr('unreadOnly')),
                    selected: _unreadOnly,
                    onSelected: (v) => setState(() {
                      _unreadOnly = v;
                      _future = _load();
                    }),
                  ),
                  const SizedBox(width: 8),
                  if (unread > 0)
                    TextButton.icon(
                      onPressed: _markAll,
                      icon: const Icon(Icons.done_all, size: 18),
                      label: Text(context.tr('markAllRead')),
                    ),
                ],
              ),
              const SizedBox(height: 10),
              for (final item in items)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Card(
                    child: ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 8),
                      leading: Container(
                        width: 42,
                        height: 42,
                        decoration: BoxDecoration(
                          color: item['is_read'] == true
                              ? Theme.of(context).colorScheme.surfaceContainerHighest
                              : Theme.of(context).colorScheme.primaryContainer,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(
                          _iconFor(item['type']?.toString()),
                          color: item['is_read'] == true
                              ? Theme.of(context).colorScheme.onSurfaceVariant
                              : Theme.of(context).colorScheme.onPrimaryContainer,
                          size: 20,
                        ),
                      ),
                      title: Text(
                        item['title']?.toString() ?? '',
                        style: TextStyle(fontWeight: item['is_read'] == true ? FontWeight.w500 : FontWeight.w700),
                      ),
                      subtitle: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const SizedBox(height: 3),
                          Text(item['body']?.toString() ?? ''),
                          const SizedBox(height: 5),
                          Text(
                            formatDateTime(item['created_at']?.toString()),
                            style: TextStyle(
                              fontSize: 10,
                              color: Theme.of(context).colorScheme.onSurfaceVariant,
                            ),
                          ),
                        ],
                      ),
                      trailing: item['is_read'] == true
                          ? null
                          : IconButton(
                              tooltip: context.tr('markRead'),
                              onPressed: () => _markRead(item['id'].toString()),
                              icon: const Icon(Icons.done_rounded),
                            ),
                    ),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  IconData _iconFor(String? type) {
    switch (type) {
      case 'appointment_created':
      case 'appointment_confirmed':
      case 'appointment_cancelled':
      case 'appointment_change_requested':
      case 'appointment_rescheduled':
      case 'appointment':
        return Icons.event_rounded;
      case 'study_report_submitted':
      case 'missing_report_reminder':
      case 'report':
        return Icons.menu_book_rounded;
      case 'parent_contact_request':
      case 'contact_request_update':
      case 'contact_request':
        return Icons.support_agent_rounded;
      default:
        return Icons.notifications_rounded;
    }
  }
}
