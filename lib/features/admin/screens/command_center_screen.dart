import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import '../../../core/constants/app_colors.dart';
import '../../../core/services/api_service.dart';

class CommandCenterScreen extends StatefulWidget {
  const CommandCenterScreen({super.key});

  @override
  State<CommandCenterScreen> createState() => _CommandCenterScreenState();
}

class _CommandCenterScreenState extends State<CommandCenterScreen> {
  bool _isLoading = true;
  Map<String, dynamic>? _telemetry;
  bool _isDisasterActive = false;

  @override
  void initState() {
    super.initState();
    _fetchTelemetry();
  }

  Future<void> _fetchTelemetry() async {
    setState(() => _isLoading = true);
    try {
      final response = await http.get(
        Uri.parse('${ApiService.baseUrl}/orgs/command-center/metrics/'),
        headers: {
          'Content-Type': 'application/json',
          if (ApiService.authToken != null) 'Authorization': 'Bearer ${ApiService.authToken}',
          if (ApiService.activeTenantId != null) 'X-Tenant-ID': ApiService.activeTenantId!,
        },
      );

      if (response.statusCode == 200) {
        final data = jsonDecode(response.body) as Map<String, dynamic>;
        setState(() {
          _telemetry = data;
          _isLoading = false;
        });
      } else {
        _setMockTelemetry();
      }
    } catch (_) {
      _setMockTelemetry();
    }
  }

  void _setMockTelemetry() {
    setState(() {
      _telemetry = {
        'organization_name': 'CareLink Kerala — State Operations Command Center',
        'patient_metrics': {
          'total_active_patients': 1240,
          'bedridden_category_a': 342,
          'semi_mobile_category_b': 415,
          'mobile_chronic_category_c': 310,
          'supportive_category_d': 173,
          'critical_high_risk_patients': 18,
        },
        'field_operations': {
          'today_scheduled_visits': 48,
          'today_completed_visits': 31,
          'today_in_progress_visits': 9,
          'today_pending_visits': 8,
          'completion_rate_percent': 64.5,
          'active_care_teams_deployed': 12,
        },
        'emergency_status': {
          'active_critical_alerts': 2,
          'active_high_severity_alerts': 5,
          'pending_emergency_blood_requests': 3,
          'system_status': 'CRITICAL_ATTENTION_REQUIRED',
        },
        'inventory_health': {
          'low_stock_medicines_count': 7,
          'out_of_stock_medicines_count': 1,
        }
      };
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = isDark ? AppColors.darkBackground : AppColors.background;
    final surface = isDark ? AppColors.darkSurface : AppColors.surface;
    final textPrimary = isDark ? AppColors.darkTextPrimary : AppColors.textPrimary;
    final textSecondary = isDark ? AppColors.darkTextSecondary : AppColors.textSecondary;

    return Scaffold(
      backgroundColor: bg,
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'CareLink Command Center',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
            ),
            Text(
              _telemetry?['organization_name'] ?? 'Statewide Clinical Operations',
              style: TextStyle(fontSize: 11, color: isDark ? Colors.white70 : Colors.white),
            ),
          ],
        ),
        backgroundColor: AppColors.brandNavy,
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Refresh Telemetry',
            onPressed: _fetchTelemetry,
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _fetchTelemetry,
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _buildDisasterBanner(isDark),
                    const SizedBox(height: 16),
                    _buildEmergencyStatusBar(isDark),
                    const SizedBox(height: 16),
                    _buildSectionHeader('Clinical Triage & Patient Telemetry', Icons.people_alt, textPrimary),
                    const SizedBox(height: 8),
                    _buildPatientMetricsGrid(surface, textPrimary, textSecondary),
                    const SizedBox(height: 16),
                    _buildSectionHeader('Field Nursing & Home Visits Today', Icons.route, textPrimary),
                    const SizedBox(height: 8),
                    _buildFieldOperationsCard(surface, textPrimary, textSecondary),
                    const SizedBox(height: 16),
                    _buildSectionHeader('Logistics & Pharmacy Health', Icons.medication, textPrimary),
                    const SizedBox(height: 8),
                    _buildLogisticsCard(surface, textPrimary, textSecondary),
                  ],
                ),
              ),
            ),
    );
  }

  Widget _buildDisasterBanner(bool isDark) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: _isDisasterActive ? AppColors.dangerSurface : (isDark ? AppColors.darkSurface : AppColors.surface),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: _isDisasterActive ? AppColors.danger : AppColors.cardBorder,
          width: _isDisasterActive ? 2 : 1,
        ),
      ),
      child: Row(
        children: [
          Icon(
            _isDisasterActive ? Icons.warning_amber_rounded : Icons.shield_outlined,
            color: _isDisasterActive ? AppColors.danger : AppColors.brandTeal,
            size: 28,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _isDisasterActive ? 'DISASTER MODE ACTIVE' : 'Disaster / Mass-Casualty Standby',
                  style: TextStyle(
                    fontWeight: FontWeight.bold,
                    color: _isDisasterActive ? AppColors.danger : AppColors.brandNavy,
                  ),
                ),
                Text(
                  _isDisasterActive
                      ? 'Priority evacuation active for Category A bedridden patients.'
                      : 'Kerala State Disaster Management Authority Standby Mode (1077).',
                  style: const TextStyle(fontSize: 12, color: Colors.grey),
                ),
              ],
            ),
          ),
          Switch(
            value: _isDisasterActive,
            activeColor: AppColors.danger,
            onChanged: (val) {
              setState(() => _isDisasterActive = val);
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text(val ? 'Disaster Mode Activated' : 'Disaster Mode Deactivated'),
                  backgroundColor: val ? AppColors.danger : AppColors.brandTeal,
                ),
              );
            },
          ),
        ],
      ),
    );
  }

  Widget _buildEmergencyStatusBar(bool isDark) {
    final em = _telemetry?['emergency_status'] ?? {};
    final criticalCount = em['active_critical_alerts'] ?? 0;
    final bloodRequests = em['pending_emergency_blood_requests'] ?? 0;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: criticalCount > 0
              ? [const Color(0xFFB91C1C), const Color(0xFFEF4444)]
              : [AppColors.brandNavy, AppColors.brandTeal],
        ),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceAround,
        children: [
          _buildStatusBarItem(
            icon: Icons.emergency,
            count: '$criticalCount',
            label: 'Critical Alerts',
          ),
          Container(width: 1, height: 36, color: Colors.white24),
          _buildStatusBarItem(
            icon: Icons.bloodtype,
            count: '$bloodRequests',
            label: 'Blood SOS',
          ),
          Container(width: 1, height: 36, color: Colors.white24),
          _buildStatusBarItem(
            icon: Icons.medical_services,
            count: '${_telemetry?['field_operations']?['active_care_teams_deployed'] ?? 0}',
            label: 'Teams Active',
          ),
        ],
      ),
    );
  }

  Widget _buildStatusBarItem({required IconData icon, required String count, required String label}) {
    return Column(
      children: [
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, color: Colors.white, size: 16),
            const SizedBox(width: 4),
            Text(
              count,
              style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 18),
            ),
          ],
        ),
        Text(
          label,
          style: const TextStyle(color: Colors.white70, fontSize: 11),
        ),
      ],
    );
  }

  Widget _buildSectionHeader(String title, IconData icon, Color textColor) {
    return Row(
      children: [
        Icon(icon, size: 18, color: AppColors.brandTeal),
        const SizedBox(width: 8),
        Text(
          title,
          style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: textColor),
        ),
      ],
    );
  }

  Widget _buildPatientMetricsGrid(Color surface, Color textPrimary, Color textSecondary) {
    final pm = _telemetry?['patient_metrics'] ?? {};

    return GridView.count(
      crossAxisCount: 2,
      crossAxisSpacing: 10,
      mainAxisSpacing: 10,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      childAspectRatio: 1.6,
      children: [
        _buildMetricTile(
          surface: surface,
          label: 'Total Active Patients',
          value: '${pm['total_active_patients'] ?? 0}',
          color: AppColors.brandNavy,
          icon: Icons.personal_injury,
          textPrimary: textPrimary,
          textSecondary: textSecondary,
        ),
        _buildMetricTile(
          surface: surface,
          label: 'Category A (Bedridden)',
          value: '${pm['bedridden_category_a'] ?? 0}',
          color: AppColors.danger,
          icon: Icons.airline_seat_flat,
          textPrimary: textPrimary,
          textSecondary: textSecondary,
        ),
        _buildMetricTile(
          surface: surface,
          label: 'Category B (Semi-mobile)',
          value: '${pm['semi_mobile_category_b'] ?? 0}',
          color: AppColors.warning,
          icon: Icons.accessible,
          textPrimary: textPrimary,
          textSecondary: textSecondary,
        ),
        _buildMetricTile(
          surface: surface,
          label: 'High-Risk Critical',
          value: '${pm['critical_high_risk_patients'] ?? 0}',
          color: const Color(0xFFDC2626),
          icon: Icons.warning,
          textPrimary: textPrimary,
          textSecondary: textSecondary,
        ),
      ],
    );
  }

  Widget _buildMetricTile({
    required Color surface,
    required String label,
    required String value,
    required Color color,
    required IconData icon,
    required Color textPrimary,
    required Color textSecondary,
  }) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.cardBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                value,
                style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: color),
              ),
              Icon(icon, color: color.withOpacity(0.8), size: 20),
            ],
          ),
          Text(
            label,
            style: TextStyle(fontSize: 12, color: textSecondary),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }

  Widget _buildFieldOperationsCard(Color surface, Color textPrimary, Color textSecondary) {
    final fo = _telemetry?['field_operations'] ?? {};
    final scheduled = fo['today_scheduled_visits'] ?? 0;
    final completed = fo['today_completed_visits'] ?? 0;
    final inProgress = fo['today_in_progress_visits'] ?? 0;
    final pending = fo['today_pending_visits'] ?? 0;
    final rate = fo['completion_rate_percent'] ?? 0.0;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.cardBorder),
      ),
      child: Column(
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Progress: $completed / $scheduled Visits', style: TextStyle(fontWeight: FontWeight.bold, color: textPrimary)),
              Text('$rate%', style: const TextStyle(fontWeight: FontWeight.bold, color: AppColors.brandTeal)),
            ],
          ),
          const SizedBox(height: 8),
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: LinearProgressIndicator(
              value: scheduled > 0 ? (completed / scheduled) : 0,
              minHeight: 8,
              backgroundColor: Colors.grey.shade200,
              valueColor: const AlwaysStoppedAnimation(AppColors.brandTeal),
            ),
          ),
          const SizedBox(height: 12),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _buildMiniStatus('Completed', '$completed', AppColors.success),
              _buildMiniStatus('In-Progress', '$inProgress', AppColors.warning),
              _buildMiniStatus('Pending', '$pending', Colors.grey),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildMiniStatus(String label, String count, Color color) {
    return Column(
      children: [
        Text(count, style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: color)),
        Text(label, style: const TextStyle(fontSize: 11, color: Colors.grey)),
      ],
    );
  }

  Widget _buildLogisticsCard(Color surface, Color textPrimary, Color textSecondary) {
    final inv = _telemetry?['inventory_health'] ?? {};
    final lowStock = inv['low_stock_medicines_count'] ?? 0;
    final outOfStock = inv['out_of_stock_medicines_count'] ?? 0;

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.cardBorder),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceAround,
        children: [
          Row(
            children: [
              const Icon(Icons.warning_amber, color: AppColors.warning, size: 20),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('$lowStock Items', style: TextStyle(fontWeight: FontWeight.bold, color: textPrimary)),
                  const Text('Low Stock Medicines', style: TextStyle(fontSize: 11, color: Colors.grey)),
                ],
              ),
            ],
          ),
          Container(width: 1, height: 30, color: AppColors.cardBorder),
          Row(
            children: [
              const Icon(Icons.error_outline, color: AppColors.danger, size: 20),
              const SizedBox(width: 8),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('$outOfStock Items', style: TextStyle(fontWeight: FontWeight.bold, color: textPrimary)),
                  const Text('Out of Stock Medicines', style: TextStyle(fontSize: 11, color: Colors.grey)),
                ],
              ),
            ],
          ),
        ],
      ),
    );
  }
}
