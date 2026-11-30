-- Register standing curls, floor push-ups and bilateral lateral raises.
alter table public.uploads drop constraint if exists uploads_lift_check;
alter table public.uploads add constraint uploads_lift_check check (lift in (
  'squat', 'deadlift', 'bench_press', 'overhead_press', 'romanian_deadlift', 'bicep_curl', 'push_up', 'lateral_raise'
));
alter table public.analyses drop constraint if exists analyses_lift_check;
alter table public.analyses add constraint analyses_lift_check check (lift in (
  'squat', 'deadlift', 'bench_press', 'overhead_press', 'romanian_deadlift', 'bicep_curl', 'push_up', 'lateral_raise'
));
alter table public.faults drop constraint if exists faults_lift_check;
alter table public.faults add constraint faults_lift_check check (lift in (
  'squat', 'deadlift', 'bench_press', 'overhead_press', 'romanian_deadlift', 'bicep_curl', 'push_up', 'lateral_raise'
));
alter table public.moderation_log drop constraint if exists moderation_log_lift_check;
alter table public.moderation_log add constraint moderation_log_lift_check check (lift in (
  'squat', 'deadlift', 'bench_press', 'overhead_press', 'romanian_deadlift', 'bicep_curl', 'push_up', 'lateral_raise'
));

-- Append the defaults in app.faults. Keep saved thresholds and decisions if a seed already exists.
insert into public.faults (lift, id, name, short_name, category, metric, metric_label, threshold, direction, unit,
                           views, joints, label_format, position)
select v.lift, v.id, v.name, v.short_name, v.category, v.metric, v.metric_label, v.threshold, v.direction, v.unit,
       v.views, v.joints, v.label_format, (select coalesce(max(position), 0) from public.faults) + v.ord
from (values
  ('bicep_curl', 'curl_upper_arm_moves', 'Upper arm moves away from the torso', 'upper-arm travel', 'technique',
   'curl_upper_arm_travel_deg', 'upper-arm angle change', 22.0, 'above', '°', array['side'], array['hips', 'shoulders', 'elbows'],
   'Upper-arm change {value:.0f}°', 1),
  ('bicep_curl', 'curl_incomplete_lowering', 'Elbow stays bent after lowering', 'elbow stays bent', 'technique',
   'curl_finish_elbow_deg', 'elbow angle at the finish', 150.0, 'below', '°', array['side'], array['shoulders', 'elbows', 'wrists'],
   'Finish elbow {value:.0f}°', 2),
  ('push_up', 'push_up_shallow', 'Elbow bends only a little on the descent', 'shallow descent', 'technique',
   'push_up_bottom_elbow_deg', 'elbow angle at the bottom', 110.0, 'above', '°', array['side'], array['shoulders', 'elbows', 'wrists'],
   'Bottom elbow {value:.0f}°', 3),
  ('push_up', 'push_up_hips_out_of_line', 'Hips move out of line with shoulders and ankles', 'hip alignment', 'technique',
   'push_up_hip_bend_deg', 'bend at the hips', 22.0, 'above', '°', array['side'], array['shoulders', 'hips', 'ankles'],
   'Hip bend {value:.0f}°', 4),
  ('lateral_raise', 'raise_below_target', 'Upper arm stays below shoulder height', 'low arm height', 'technique',
   'raise_peak_elevation_deg', 'upper-arm elevation', 70.0, 'below', '°', array['front'], array['shoulders', 'elbows'],
   'Upper-arm elevation {value:.0f}°', 5),
  ('lateral_raise', 'raise_elbows_fold', 'Elbow bends substantially near the top', 'elbow bend', 'technique',
   'raise_peak_elbow_deg', 'elbow angle at the top', 135.0, 'below', '°', array['front'], array['shoulders', 'elbows', 'wrists'],
   'Top elbow {value:.0f}°', 6)
) as v(lift, id, name, short_name, category, metric, metric_label, threshold, direction, unit, views, joints, label_format, ord)
on conflict (lift, id) do nothing;
