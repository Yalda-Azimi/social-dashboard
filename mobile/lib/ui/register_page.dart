import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/i18n.dart';
import '../core/session.dart';
import 'widgets.dart';

/// Invitation-based enrollment.
///
/// Public self-registration is intentionally disabled: a student or parent can
/// only create an account by redeeming a single-use code issued by their
/// consultant. No email, SMS or third-party login is required.
class RegisterPage extends ConsumerStatefulWidget {
  const RegisterPage({super.key});

  @override
  ConsumerState<RegisterPage> createState() => _RegisterPageState();
}

enum _Mode { activate, recover }

class _RegisterPageState extends ConsumerState<RegisterPage> {
  final _formKey = GlobalKey<FormState>();
  final _code = TextEditingController();
  final _username = TextEditingController();
  final _name = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  final _recoveryCode = TextEditingController();
  bool _obscure = true;
  _Mode _mode = _Mode.activate;

  @override
  void dispose() {
    _code.dispose();
    _username.dispose();
    _name.dispose();
    _password.dispose();
    _confirm.dispose();
    _recoveryCode.dispose();
    super.dispose();
  }

  bool _passwordValid(String value) =>
      value.length >= 8 &&
      value.contains(RegExp(r'[A-Za-z]')) &&
      value.contains(RegExp(r'[0-9]'));

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    if (_password.text != _confirm.text) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('passwordMismatch'))),
      );
      return;
    }
    FocusScope.of(context).unfocus();
    final controller = ref.read(sessionProvider.notifier);

    if (_mode == _Mode.recover) {
      final ok = await controller.recover(
        username: _username.text,
        recoveryCode: _recoveryCode.text,
        newPassword: _password.text,
      );
      if (!mounted) return;
      if (!ok) {
        _showError();
        return;
      }
      context.go('/dashboard');
      return;
    }

    final codes = await controller.activate(
      code: _code.text,
      username: _username.text,
      fullName: _name.text,
      password: _password.text,
    );
    if (!mounted) return;
    if (codes == null) {
      _showError();
      return;
    }
    await _showRecoveryCodes(codes);
    if (!mounted) return;
    context.go('/dashboard');
  }

  void _showError() {
    final raw = ref.read(sessionProvider).error ?? '';
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(raw.isEmpty ? context.tr('invalidLogin') : raw)),
    );
  }

  Future<void> _showRecoveryCodes(List<String> codes) async {
    if (codes.isEmpty) return;
    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        title: Text(context.tr('recoveryCodesTitle')),
        content: SizedBox(
          width: 420,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                context.tr('recoveryCodesWarning'),
                style: const TextStyle(height: 1.5),
              ),
              const SizedBox(height: 14),
              SelectableText(
                codes.join('\n'),
                style: const TextStyle(
                  fontFamily: 'monospace',
                  fontSize: 16,
                  height: 1.8,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(context).pop(),
            child: Text(context.tr('continueToApp')),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionProvider);
    final scheme = Theme.of(context).colorScheme;
    final isRecover = _mode == _Mode.recover;

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 20, 16, 28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: FadeSlideIn(
                child: Card(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(22, 24, 22, 22),
                    child: Form(
                      key: _formKey,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              IconButton(
                                tooltip: context.tr('backToLogin'),
                                onPressed: () => context.go('/login'),
                                icon: const Icon(Icons.arrow_back_rounded),
                              ),
                              const Spacer(),
                              const GradientMark(size: 38),
                            ],
                          ),
                          const SizedBox(height: 8),
                          Text(
                            isRecover
                                ? context.tr('recoverTitle')
                                : context.tr('activationTitle'),
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          const SizedBox(height: 6),
                          Text(
                            isRecover
                                ? context.tr('recoverSubtitle')
                                : context.tr('activationSubtitle'),
                            style: TextStyle(
                              color: scheme.onSurfaceVariant,
                              height: 1.5,
                            ),
                          ),
                          const SizedBox(height: 20),
                          if (!isRecover) ...[
                            TextFormField(
                              controller: _code,
                              textInputAction: TextInputAction.next,
                              textCapitalization:
                                  TextCapitalization.characters,
                              decoration: InputDecoration(
                                labelText: context.tr('invitationCode'),
                                prefixIcon:
                                    const Icon(Icons.confirmation_number_outlined),
                              ),
                              validator: (value) =>
                                  (value ?? '').trim().length < 8
                                  ? context.tr('invitationCode')
                                  : null,
                            ),
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _name,
                              textInputAction: TextInputAction.next,
                              textCapitalization: TextCapitalization.words,
                              decoration: InputDecoration(
                                labelText: context.tr('fullName'),
                                prefixIcon: const Icon(Icons.badge_outlined),
                              ),
                              validator: (value) =>
                                  (value ?? '').trim().length < 2
                                  ? context.tr('nameTooShort')
                                  : null,
                            ),
                            const SizedBox(height: 14),
                          ],
                          TextFormField(
                            controller: _username,
                            textInputAction: TextInputAction.next,
                            autocorrect: false,
                            enableSuggestions: false,
                            decoration: InputDecoration(
                              labelText: context.tr('username'),
                              helperText: context.tr('usernameHint'),
                              prefixIcon: const Icon(Icons.person_outline),
                            ),
                            validator: (value) {
                              final v = (value ?? '').trim();
                              if (v.length < 3 || v.length > 40) {
                                return context.tr('usernameHint');
                              }
                              if (!RegExp(r'^[A-Za-z0-9_.-]+$').hasMatch(v)) {
                                return context.tr('usernameHint');
                              }
                              return null;
                            },
                          ),
                          if (isRecover) ...[
                            const SizedBox(height: 14),
                            TextFormField(
                              controller: _recoveryCode,
                              textInputAction: TextInputAction.next,
                              textCapitalization:
                                  TextCapitalization.characters,
                              decoration: InputDecoration(
                                labelText: context.tr('recoveryCode'),
                                prefixIcon: const Icon(Icons.key_outlined),
                              ),
                              validator: (value) =>
                                  (value ?? '').trim().length < 8
                                  ? context.tr('recoveryCode')
                                  : null,
                            ),
                          ],
                          const SizedBox(height: 14),
                          TextFormField(
                            controller: _password,
                            obscureText: _obscure,
                            textInputAction: TextInputAction.next,
                            autofillHints: const [AutofillHints.newPassword],
                            decoration: InputDecoration(
                              labelText: isRecover
                                  ? context.tr('newPassword')
                                  : context.tr('password'),
                              prefixIcon: const Icon(Icons.lock_outline),
                              suffixIcon: IconButton(
                                tooltip: _obscure ? 'Show' : 'Hide',
                                onPressed: () =>
                                    setState(() => _obscure = !_obscure),
                                icon: Icon(
                                  _obscure
                                      ? Icons.visibility_outlined
                                      : Icons.visibility_off_outlined,
                                ),
                              ),
                            ),
                            validator: (value) => _passwordValid(value ?? '')
                                ? null
                                : context.tr('passwordRule'),
                          ),
                          const SizedBox(height: 14),
                          TextFormField(
                            controller: _confirm,
                            obscureText: _obscure,
                            textInputAction: TextInputAction.done,
                            onFieldSubmitted: (_) => _submit(),
                            decoration: InputDecoration(
                              labelText: context.tr('confirmPassword'),
                              prefixIcon: const Icon(Icons.lock_reset_outlined),
                            ),
                            validator: (value) => value == _password.text
                                ? null
                                : context.tr('passwordMismatch'),
                          ),
                          const SizedBox(height: 18),
                          SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                              onPressed: session.busy ? null : _submit,
                              icon: session.busy
                                  ? const SizedBox(
                                      width: 18,
                                      height: 18,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : Icon(
                                      isRecover
                                          ? Icons.lock_open_rounded
                                          : Icons.how_to_reg_rounded,
                                    ),
                              label: Text(
                                isRecover
                                    ? context.tr('recoverAccount')
                                    : context.tr('activateAccount'),
                              ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          Center(
                            child: TextButton.icon(
                              onPressed: session.busy
                                  ? null
                                  : () => setState(() {
                                      _mode = isRecover
                                          ? _Mode.activate
                                          : _Mode.recover;
                                      _formKey.currentState?.reset();
                                    }),
                              icon: Icon(
                                isRecover
                                    ? Icons.person_add_alt_1_rounded
                                    : Icons.key_rounded,
                                size: 18,
                              ),
                              label: Text(
                                isRecover
                                    ? context.tr('iHaveInvitation')
                                    : context.tr('recoverAccount'),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
