import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

class _NavItem {
  const _NavItem(this.path, this.icon, this.selectedIcon, this.labelKey);
  final String path;
  final IconData icon;
  final IconData selectedIcon;
  final String labelKey;
}

List<_NavItem> _itemsFor(String role) {
  final common = <_NavItem>[
    const _NavItem('/dashboard', Icons.space_dashboard_outlined, Icons.space_dashboard_rounded, 'dashboard'),
    const _NavItem('/appointments', Icons.event_outlined, Icons.event_rounded, 'appointments'),
    const _NavItem('/reports', Icons.menu_book_outlined, Icons.menu_book_rounded, 'reports'),
  ];
  // Direct messaging is for consultant <-> student/parent only.
  if (role == 'consultant' || role == 'student' || role == 'parent') {
    common.add(const _NavItem('/chat', Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, 'messages'));
  }
  if (role == 'consultant') {
    common.insert(2, const _NavItem('/availability', Icons.calendar_month_outlined, Icons.calendar_month_rounded, 'availability'));
  }
  final roleItem = switch (role) {
    'consultant' => const _NavItem('/people', Icons.groups_outlined, Icons.groups_rounded, 'students'),
    'parent' => const _NavItem('/people', Icons.family_restroom_outlined, Icons.family_restroom_rounded, 'children'),
    'admin' => const _NavItem('/people', Icons.manage_accounts_outlined, Icons.manage_accounts_rounded, 'users'),
    _ => const _NavItem('/people', Icons.person_outline, Icons.person_rounded, 'profile'),
  };
  final contacts = const _NavItem('/contacts', Icons.support_agent_outlined, Icons.support_agent_rounded, 'contacts');
  final notifications = const _NavItem('/notifications', Icons.notifications_outlined, Icons.notifications_rounded, 'notifications');
  final settings = const _NavItem('/settings', Icons.settings_outlined, Icons.settings_rounded, 'settings');
  if (role == 'student') {
    return [...common, roleItem, notifications, settings];
  }
  // Admin has no chat; keep nav clean.
  return [...common, roleItem, contacts, notifications, settings];
}

final unreadNotificationsProvider = FutureProvider.autoDispose<int>((ref) async {
  final data = asMap(await ref.watch(apiProvider).get('/notifications/unread-count'));
  return asInt(data['unread_count']);
});

class AppShell extends ConsumerWidget {
  const AppShell({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(sessionProvider);
    final path = GoRouterState.of(context).uri.path;
    final items = _itemsFor(session.role);
    final wide = MediaQuery.sizeOf(context).width >= 880;
    final scheme = Theme.of(context).colorScheme;

    final primaryItems = <_NavItem>[
      items.first,
      items[1],
      items[2],
      items[3],
    ];
    final moreItems = items.where((item) => !primaryItems.contains(item)).toList();

    final title = items
            .where((item) => path.startsWith(item.path))
            .map((item) => context.tr(item.labelKey))
            .firstOrNull ??
        context.tr('dashboard');

    if (wide) {
      return Scaffold(
        body: Row(
          children: [
            NavigationRail(
              selectedIndex: items.indexWhere((item) => path.startsWith(item.path)),
              onDestinationSelected: (index) => context.go(items[index].path),
              extended: MediaQuery.sizeOf(context).width >= 1180,
              minWidth: 82,
              leading: Padding(
                padding: const EdgeInsets.only(top: 18, bottom: 22),
                child: GestureDetector(
                  onTap: () => context.go('/dashboard'),
                  child: const GradientMark(size: 42),
                ),
              ),
              labelType: MediaQuery.sizeOf(context).width >= 1180
                  ? NavigationRailLabelType.none
                  : NavigationRailLabelType.all,
              destinations: [
                for (final item in items)
                  NavigationRailDestination(
                    icon: Icon(item.icon),
                    selectedIcon: Icon(item.selectedIcon),
                    label: Text(context.tr(item.labelKey)),
                  ),
              ],
              trailing: Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(bottom: 22),
                      child: IconButton(
                        tooltip: context.tr('signOut'),
                        onPressed: () => ref.read(sessionProvider.notifier).logout(),
                        icon: const Icon(Icons.logout_rounded),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            VerticalDivider(width: 1, color: scheme.outlineVariant),
            Expanded(
              child: Column(
                children: [
                  _TopBar(title: title, wide: true),
                  Expanded(child: child),
                ],
              ),
            ),
          ],
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        titleSpacing: 6,
        title: Row(
          children: [
            const GradientMark(size: 32),
            const SizedBox(width: 10),
            Text(
              title,
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ],
        ),
        actions: [
          Consumer(builder: (context, ref, _) {
            final unread = ref.watch(unreadNotificationsProvider).valueOrNull ?? 0;
            return IconButton(
              onPressed: () {
                ref.invalidate(unreadNotificationsProvider);
                context.go('/notifications');
              },
              icon: Badge(
                isLabelVisible: unread > 0,
                label: Text('$unread'),
                child: const Icon(Icons.notifications_none_rounded),
              ),
            );
          }),
          IconButton(
            onPressed: () => context.go('/settings'),
            icon: AvatarCircle(name: session.name, size: 30),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: child,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _mobileIndex(primaryItems, path),
        onDestinationSelected: (index) {
          if (index < primaryItems.length) {
            context.go(primaryItems[index].path);
            return;
          }
          _showMoreSheet(context, ref, moreItems);
        },
        destinations: [
          for (final item in primaryItems)
            NavigationDestination(
              icon: Icon(item.icon),
              selectedIcon: Icon(item.selectedIcon),
              label: context.tr(item.labelKey),
            ),
          NavigationDestination(
            icon: const Icon(Icons.grid_view_outlined),
            selectedIcon: const Icon(Icons.grid_view_rounded),
            label: context.tr('more'),
          ),
        ],
      ),
    );
  }
}

int _mobileIndex(List<_NavItem> primaryItems, String path) {
  final index = primaryItems.indexWhere((item) => path.startsWith(item.path));
  return index == -1 ? primaryItems.length : index;
}

void _showMoreSheet(
  BuildContext context,
  WidgetRef ref,
  List<_NavItem> items,
) {
  final scheme = Theme.of(context).colorScheme;
  showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (sheetContext) {
      return SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final item in items)
                ListTile(
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                  ),
                  leading: Icon(item.selectedIcon, color: scheme.primary),
                  title: Text(context.tr(item.labelKey)),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: () {
                    Navigator.of(sheetContext).pop();
                    context.go(item.path);
                  },
                ),
              const Divider(),
              ListTile(
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                ),
                leading: Icon(Icons.logout_rounded, color: scheme.error),
                title: Text(context.tr('signOut')),
                onTap: () {
                  Navigator.of(sheetContext).pop();
                  ref.read(sessionProvider.notifier).logout();
                },
              ),
            ],
          ),
        ),
      );
    },
  );
}

class _TopBar extends ConsumerWidget {
  const _TopBar({required this.title, required this.wide});
  final String title;
  final bool wide;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final session = ref.watch(sessionProvider);
    final scheme = Theme.of(context).colorScheme;
    return Container(
      height: 72,
      padding: const EdgeInsets.symmetric(horizontal: 28),
      decoration: BoxDecoration(
        color: scheme.surface,
        border: Border(bottom: BorderSide(color: scheme.outlineVariant)),
      ),
      child: Row(
        children: [
          Text(title, style: Theme.of(context).textTheme.titleLarge),
          const Spacer(),
          Consumer(builder: (context, ref, _) {
            final unread = ref.watch(unreadNotificationsProvider).valueOrNull ?? 0;
            return IconButton(
              tooltip: context.tr('notifications'),
              onPressed: () {
                ref.invalidate(unreadNotificationsProvider);
                GoRouter.of(context).go('/notifications');
              },
              icon: Badge(
                isLabelVisible: unread > 0,
                label: Text('$unread'),
                child: const Icon(Icons.notifications_none_rounded),
              ),
            );
          }),
          const SizedBox(width: 10),
          PopupMenuButton<String>(
            onSelected: (value) {
              if (value == 'settings') GoRouter.of(context).go('/settings');
              if (value == 'logout') ref.read(sessionProvider.notifier).logout();
            },
            itemBuilder: (context) => [
              PopupMenuItem(
                enabled: false,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(session.name, style: const TextStyle(fontWeight: FontWeight.w700)),
                    Text(session.email, style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant)),
                  ],
                ),
              ),
              const PopupMenuDivider(),
              PopupMenuItem(value: 'settings', child: Text(context.tr('settings'))),
              PopupMenuItem(value: 'logout', child: Text(context.tr('signOut'))),
            ],
            child: Row(
              children: [
                AvatarCircle(name: session.name),
                const SizedBox(width: 10),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      session.name,
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
                    ),
                    Text(
                      roleLabel(context, session.role),
                      style: TextStyle(fontSize: 11, color: scheme.onSurfaceVariant),
                    ),
                  ],
                ),
                const SizedBox(width: 6),
                const Icon(Icons.expand_more_rounded, size: 18),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
