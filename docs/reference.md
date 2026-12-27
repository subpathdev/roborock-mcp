# Tools and metrics

## MCP tools

| Tool | Moves the robot | What it does |
| :--- | :--- | :--- |
| `get_status` | no | State, battery, current or last run, errors, LAN or cloud |
| `get_consumables` | no | Wear of brushes, filter, sensors and dock parts |
| `get_history` | no | Totals and the last run |
| `list_rooms` | no | Room names as set in the Roborock app |
| `start` | yes | Clean everything, or resume a paused run |
| `clean_rooms` | yes | Clean the named rooms; an unknown name moves nothing |
| `pause` | yes | Pause the current run |
| `return_to_dock` | yes | Go back to the dock |

## Metrics

| Metric | |
| :--- | :--- |
| `roborock_signed_in` | A Roborock login is stored |
| `roborock_up` | The last poll succeeded |
| `roborock_last_success_timestamp_seconds` | When it did |
| `roborock_poll_errors_total` | Failed polls |
| `roborock_info{name,model,protocol,firmware}` | The vacuum, always 1 |
| `roborock_state{state}` | 1 for the current state: idle, cleaning, returning, paused, charging, charged, dock_busy, updating, offline, error, unknown |
| `roborock_local_connection` | 1 over the LAN, 0 over the cloud |
| `roborock_battery_ratio` | 0 to 1 |
| `roborock_cleaning_time_seconds` | Current or last run |
| `roborock_cleaning_area_square_meters` | Current or last run |
| `roborock_error_code` | Robot error code, 0 is fine |
| `roborock_error{source,error}` | Present while the robot or dock reports an error |
| `roborock_consumable_remaining_ratio{part}` | Life left, 0 to 1 |
| `roborock_consumable_used_seconds{part}` | Brushes, filter, sensors, mop roller |
| `roborock_consumable_used_count{part}` | Dock parts counted in uses |
| `roborock_runs_total` | Runs ever |
| `roborock_run_seconds_total` | Cleaning time ever |
| `roborock_cleaned_area_square_meters_total` | Area ever cleaned |
| `roborock_last_run_start_timestamp_seconds` | Start of the last run |
