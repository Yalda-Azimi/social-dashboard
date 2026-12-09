import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import '../core/theme.dart';
import 'consultant_dashboard.dart';
import 'widgets.dart';

class DashboardPage extends ConsumerStatefulWidget {
  const DashboardPage({super.key});

  @override
  ConsumerState<DashboardPage> createState() => _DashboardPageState();
}

class _DashboardPageState extends ConsumerState<DashboardPage> {
  late Future<Map<String, dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<Map<String, dynamic>> _load() async {
    final data = await ref.read(apiProvider).get('/dashboard/me');
    return asMap(data);
  }

  void _reload() => setState(() => _future = _load());

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    final today = DateFormat('EEEE, MMMM d').format(DateTime.now());
    return PageFrame(
      title:
          '${context.tr('welcomeBack')}، ${greetingName(context, session.name)}',
      subtitle: today,
      action: IconButton.filledTonal(
        onPressed: _reload,
        icon: const Icon(Icons.refresh_rounded),
      ),
      child: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const LoadingView();
          }
          if (snapshot.hasError) {
            return ErrorView(message: '${snapshot.error}', onRetry: _reload);
          }
          final data = snapshot.data ?? const {};
          return switch (session.role) {
            'consultant' => ConsultantDashboard(data: data, onRefresh: _reload),
            'parent' => _ParentDashboard(data: data, onRefresh: _reload),
            'admin' => _AdminDashboard(data: data, onRefresh: _reload),
            _ => _StudentDashboard(data: data, onRefresh: _reload),
          };
        },
      ),
    );
  }
}

class _HeroPanel extends StatelessWidget {
  const _HeroPanel({
    required this.eyebrow,
    required this.title,
    required this.body,
    this.action,
  });

  final String eyebrow;
  final String title;
  final String body;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return FadeSlideIn(
      child: Container(
        width: double.infinity,
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            colors: [AppColors.brandDeep, AppColors.brand, AppColors.sky],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
          borderRadius: BorderRadius.circular(26),
          boxShadow: [
            BoxShadow(
              color: AppColors.brand.withValues(alpha: 0.22),
              blurRadius: 28,
              offset: const Offset(0, 14),
            ),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(26),
          child: Stack(
            children: [
              Positioned(top: -46, right: -22, child: _Glow(size: 170)),
              Positioned(
                bottom: -70,
                left: -30,
                child: _Glow(size: 210, delay: const Duration(seconds: 2)),
              ),
              Padding(
                padding: const EdgeInsets.all(26),
                child: LayoutBuilder(
                  builder: (context, constraints) {
                    final compact = constraints.maxWidth < 580;
                    final copy = Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          eyebrow.toUpperCase(),
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.82),
                            fontSize: 11,
                            fontWeight: FontWeight.w800,
                            letterSpacing:
                                Localizations.localeOf(context).languageCode ==
                                    'fa'
                                ? 0
                                : 1.2,
                          ),
                        ),
                        const SizedBox(height: 10),
                        Text(
                          title,
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: compact ? 22 : 25,
                            height: 1.3,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -0.3,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          body,
                          style: TextStyle(
                            color: Colors.white.withValues(alpha: 0.8),
                            height: 1.55,
                          ),
                        ),
                      ],
                    );
                    if (compact) {
                      return Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          copy,
                          if (action != null) ...[
                            const SizedBox(height: 18),
                            action!,
                          ],
                        ],
                      );
                    }
                    return Row(
                      children: [
                        Expanded(child: copy),
                        if (action != null) ...[
                          const SizedBox(width: 18),
                          action!,
                        ],
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Glow extends StatefulWidget {
  const _Glow({required this.size, this.delay = Duration.zero});
  final double size;
  final Duration delay;

  @override
  State<_Glow> createState() => _GlowState();
}

class _GlowState extends State<_Glow> with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 6),
  );
  late final Animation<double> _pulse = CurvedAnimation(
    parent: _controller,
    curve: Curves.easeInOut,
  );

  @override
  void initState() {
    super.initState();
    Future<void>.delayed(widget.delay, () {
      if (mounted) _controller.repeat(reverse: true);
    });
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _pulse,
      builder: (context, child) {
        final value = _pulse.value;
        return Transform.scale(
          scale: 1 + value * 0.12,
          child: Container(
            width: widget.size,
            height: widget.size,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: Colors.white.withValues(alpha: 0.07 + value * 0.05),
              border: Border.all(
                color: Colors.white.withValues(alpha: 0.06 + value * 0.06),
              ),
            ),
          ),
        );
      },
    );
  }
}

class _MetricGrid extends StatelessWidget {
  const _MetricGrid({required this.metrics});

  final List<Widget> metrics;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final columns = constraints.maxWidth >= 900
            ? 4
            : (constraints.maxWidth >= 520 ? 2 : 1);
        final width = (constraints.maxWidth - (columns - 1) * 14) / columns;
        return Wrap(
          spacing: 14,
          runSpacing: 14,
          children: [
            for (final metric in metrics) SizedBox(width: width, child: metric),
          ],
        );
      },
    );
  }
}

class _QuickActions extends StatelessWidget {
  const _QuickActions({required this.actions});

  final List<(IconData, String, String)> actions;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: [
        for (final action in actions)
          OutlinedButton.icon(
            onPressed: () => context.go(action.$3),
            icon: Icon(action.$1, size: 18),
            label: Text(action.$2),
          ),
      ],
    );
  }
}

class _WeeklyBars extends StatelessWidget {
  const _WeeklyBars({required this.points, this.valueKey = 'study_minutes'});

  final List<Map<String, dynamic>> points;
  final String valueKey;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    if (points.isEmpty) {
      return Text(
        context.tr('noData'),
        style: TextStyle(color: scheme.onSurfaceVariant),
      );
    }
    final values = points.map((p) => asDouble(p[valueKey])).toList();
    final maxValue = values.fold<double>(1, (a, b) => b > a ? b : a);
    return SizedBox(
      height: 150,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          for (var i = 0; i < points.length; i++)
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 4),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.end,
                  children: [
                    Text(
                      values[i] == 0 ? '0' : values[i].round().toString(),
                      style: TextStyle(
                        fontSize: 10,
                        fontWeight: FontWeight.w700,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Container(
                      height: 18 + (88 * (values[i] / maxValue)),
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.bottomCenter,
                          end: Alignment.topCenter,
                          colors: [
                            scheme.primary.withValues(alpha: 0.5),
                            scheme.primary,
                          ],
                        ),
                        borderRadius: BorderRadius.circular(8),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      _dayLabel(points[i]['date']),
                      style: TextStyle(
                        fontSize: 9,
                        color: scheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }

  String _dayLabel(dynamic dateValue) {
    final date = DateTime.tryParse('$dateValue');
    return date == null ? '' : DateFormat('E').format(date).substring(0, 2);
  }
}

class _StudentDashboard extends StatelessWidget {
  const _StudentDashboard({required this.data, required this.onRefresh});

  final Map<String, dynamic> data;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final stats = asMap(data['stats']);
    final weekly = asMap(data['weekly']);
    final summary = asMap(weekly['summary']);
    final next = data['next_appointment'] == null
        ? null
        : asMap(data['next_appointment']);
    final trend = asListOfMaps(weekly['trend']);
    final submitted = asInt(summary['submitted_count']);
    final expected = asInt(summary['expected_count']);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _HeroPanel(
          eyebrow: context.tr('today'),
          title: asBool(stats['today_report_submitted'])
              ? context.tr('studentHeroDone')
              : context.tr('studentHeroStart'),
          body: submitted == expected
              ? context.tr('studentHeroComplete')
              : context.trp('studentHeroProgress', {
                  'submitted': '$submitted',
                  'expected': '$expected',
                }),
          action: FilledButton.tonalIcon(
            onPressed: () => context.go('/reports'),
            icon: const Icon(Icons.add_rounded),
            label: Text(context.tr('newReport')),
          ),
        ),
        const SizedBox(height: 16),
        _MetricGrid(
          metrics: [
            MetricCard(
              label: context.tr('studyTime'),
              value:
                  '${asInt(summary['study_minutes'])} ${context.tr('minutesUnit')}',
              icon: Icons.timer_outlined,
            ),
            MetricCard(
              label: context.tr('reportsSubmitted'),
              value: '$submitted/$expected',
              icon: Icons.fact_check_outlined,
              accent: AppColors.brand,
            ),
            MetricCard(
              label: context.tr('multipleChoice'),
              value: '${asInt(summary['multiple_choice_count'])}',
              icon: Icons.quiz_outlined,
              accent: AppColors.sky,
            ),
            MetricCard(
              label: context.tr('reportMissing'),
              value: '${asInt(summary['missing_count'])}',
              icon: Icons.error_outline_rounded,
              accent: asInt(summary['missing_count']) > 0
                  ? Theme.of(context).colorScheme.error
                  : Theme.of(context).colorScheme.primary,
            ),
          ],
        ),
        const SizedBox(height: 22),
        LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth > 850;
            final chart = Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SectionHeader(
                      context.tr('weeklyOverview'),
                      trailing: Text(
                        '${weekly['week_start'] ?? ''}',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                    _WeeklyBars(points: trend),
                  ],
                ),
              ),
            );
            final aside = Column(
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SectionHeader(context.tr('upcoming')),
                        if (next == null)
                          EmptyState(
                            title: context.tr('noAppointments'),
                            icon: Icons.event_busy_outlined,
                            action: FilledButton.tonal(
                              onPressed: () => context.go('/appointments'),
                              child: Text(context.tr('bookSession')),
                            ),
                          )
                        else ...[
                          Row(
                            children: [
                              AvatarCircle(
                                name: asMap(
                                  next['consultant'],
                                )['full_name']?.toString(),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      asMap(
                                            next['consultant'],
                                          )['full_name']?.toString() ??
                                          context.tr('consultantFallback'),
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                    Text(
                                      '${formatDate(next['starts_at']?.toString())} · ${formatTime(next['starts_at']?.toString())}',
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: Theme.of(
                                          context,
                                        ).colorScheme.onSurfaceVariant,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              StatusChip(next['status']?.toString()),
                            ],
                          ),
                          const SizedBox(height: 12),
                          InfoLine(
                            icon: Icons.schedule_rounded,
                            text:
                                '${asInt(next['duration_minutes'])} ${context.tr('minutesUnit')}',
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SectionHeader(context.tr('quickActions')),
                        _QuickActions(
                          actions: [
                            (
                              Icons.menu_book_rounded,
                              context.tr('reports'),
                              '/reports',
                            ),
                            (
                              Icons.event_available_rounded,
                              context.tr('appointments'),
                              '/appointments',
                            ),
                            (
                              Icons.chat_bubble_outline_rounded,
                              context.tr('messages'),
                              '/chat',
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            );
            if (!wide) {
              return Column(
                children: [chart, const SizedBox(height: 14), aside],
              );
            }
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 7, child: chart),
                const SizedBox(width: 14),
                Expanded(flex: 5, child: aside),
              ],
            );
          },
        ),
      ],
    );
  }
}

class _ParentDashboard extends StatelessWidget {
  const _ParentDashboard({required this.data, required this.onRefresh});

  final Map<String, dynamic> data;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final children = asListOfMaps(data['children']);
    final overview = asMap(data['academic_overview']);
    final summary = asMap(overview['weekly_summary']);
    final reports = asListOfMaps(data['recent_reports']);
    final selected = asMap(data['selected_student']);
    final trend = asListOfMaps(data['trend']);

    if (children.isEmpty) {
      return EmptyState(
        title: context.tr('noLinkedChildrenTitle'),
        body: context.tr('noLinkedChildrenBody'),
        icon: Icons.family_restroom_rounded,
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _HeroPanel(
          eyebrow: context.tr('parentPortal'),
          title: context.trp('parentHeroTitle', {
            'name':
                selected['full_name']?.toString() ?? context.tr('yourChild'),
          }),
          body: context.tr('parentHeroBody'),
          action: FilledButton.tonalIcon(
            onPressed: () => context.go('/contacts'),
            icon: const Icon(Icons.support_agent_rounded),
            label: Text(context.tr('contactConsultant')),
          ),
        ),
        const SizedBox(height: 16),
        _MetricGrid(
          metrics: [
            MetricCard(
              label: context.tr('childrenLinked'),
              value: '${children.length}',
              icon: Icons.family_restroom_rounded,
            ),
            MetricCard(
              label: context.tr('studyTime'),
              value:
                  '${asInt(summary['study_minutes'])} ${context.tr('minutesUnit')}',
              icon: Icons.timer_outlined,
            ),
            MetricCard(
              label: context.tr('reportsSubmitted'),
              value:
                  '${asInt(summary['submitted_count'])}/${asInt(summary['expected_count'])}',
              icon: Icons.fact_check_outlined,
              accent: AppColors.brand,
            ),
            MetricCard(
              label: context.tr('open'),
              value: '${asInt(data['open_requests_count'])}',
              icon: Icons.support_agent_outlined,
              accent: AppColors.sky,
            ),
          ],
        ),
        const SizedBox(height: 22),
        LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth > 850;
            final left = Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SectionHeader(
                      context.tr('weeklyOverview'),
                      trailing: Text('${overview['week_start'] ?? ''}'),
                    ),
                    _WeeklyBars(points: trend),
                  ],
                ),
              ),
            );
            final right = Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SectionHeader(context.tr('recentReports')),
                    if (reports.isEmpty)
                      Text(
                        context.tr('noReports'),
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                      )
                    else
                      for (final report in reports.take(5))
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: const Icon(Icons.menu_book_outlined),
                          title: Text(
                            formatDate(report['report_date']?.toString()),
                          ),
                          subtitle: Text(
                            report['study_minutes'] == null
                                ? context.tr('studyTimeHidden')
                                : '${report['study_minutes']} ${context.tr('minutesUnit')}',
                          ),
                        ),
                    const SizedBox(height: 6),
                    OutlinedButton(
                      onPressed: () => context.go('/reports'),
                      child: Text(context.tr('reports')),
                    ),
                  ],
                ),
              ),
            );
            if (!wide) {
              return Column(
                children: [left, const SizedBox(height: 14), right],
              );
            }
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 7, child: left),
                const SizedBox(width: 14),
                Expanded(flex: 5, child: right),
              ],
            );
          },
        ),
      ],
    );
  }
}

class _AdminDashboard extends StatelessWidget {
  const _AdminDashboard({required this.data, required this.onRefresh});

  final Map<String, dynamic> data;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final stats = asMap(data['stats']);
    final roles = asMap(data['users_by_role']);
    final reports = asListOfMaps(data['reports_last_7_days']);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _HeroPanel(
          eyebrow: context.tr('adminEyebrow'),
          title: context.tr('adminHeroTitle'),
          body: context.tr('adminHeroBody'),
          action: FilledButton.tonalIcon(
            onPressed: () => context.go('/people'),
            icon: const Icon(Icons.manage_accounts_rounded),
            label: Text(context.tr('users')),
          ),
        ),
        const SizedBox(height: 16),
        _MetricGrid(
          metrics: [
            MetricCard(
              label: context.tr('totalUsers'),
              value: '${asInt(stats['total_users'])}',
              icon: Icons.groups_rounded,
            ),
            MetricCard(
              label: context.tr('accounts'),
              value: '${asInt(stats['active_accounts'])}',
              icon: Icons.verified_user_outlined,
              accent: const Color(0xFF3A7A67),
            ),
            MetricCard(
              label: context.tr('reportsSubmitted'),
              value: '${asInt(stats['reports_today'])}',
              icon: Icons.menu_book_outlined,
            ),
            MetricCard(
              label: context.tr('newRequests'),
              value: '${asInt(stats['new_contact_requests'])}',
              icon: Icons.support_agent_outlined,
              accent: const Color(0xFFB26A2C),
            ),
          ],
        ),
        const SizedBox(height: 22),
        LayoutBuilder(
          builder: (context, constraints) {
            final wide = constraints.maxWidth > 850;
            final chart = Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SectionHeader(context.tr('reportsLast7Days')),
                    _WeeklyBars(points: reports, valueKey: 'count'),
                  ],
                ),
              ),
            );
            final roleCard = Card(
              child: Padding(
                padding: const EdgeInsets.all(20),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SectionHeader(context.tr('usersByRole')),
                    for (final entry in roles.entries)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 7),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                roleLabel(context, entry.key).toUpperCase(),
                                style: const TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  letterSpacing: 0.4,
                                ),
                              ),
                            ),
                            Text(
                              '${entry.value}',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ],
                        ),
                      ),
                    const Divider(height: 28),
                    OutlinedButton.icon(
                      onPressed: () => context.go('/contacts'),
                      icon: const Icon(Icons.inbox_outlined),
                      label: Text(context.tr('contactRequests')),
                    ),
                  ],
                ),
              ),
            );
            if (!wide) {
              return Column(
                children: [chart, const SizedBox(height: 14), roleCard],
              );
            }
            return Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(flex: 7, child: chart),
                const SizedBox(width: 14),
                Expanded(flex: 5, child: roleCard),
              ],
            );
          },
        ),
      ],
    );
  }
}

bool asBool(dynamic value) => value == true;
