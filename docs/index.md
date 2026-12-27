# roborock-mcp

An MCP server and Prometheus exporter for a Roborock vacuum that is set up in the Roborock app.

## Why

So that an assistant can answer "what is the vacuum doing, and which part is worn out?" and act on
"clean the kitchen", and so that state, battery, wear and errors have a history in Grafana.

## Scope

- One vacuum of one Roborock account.
- Status, consumables, history and rooms; start, clean rooms, pause and return to dock.
- Metrics for a Prometheus scrape.
- The device is not rooted or modified.

Not included: maps, schedules, suction or mop settings, and the Q7 and Q10 series (protocol `B01`).

## State

Built and tested against fakes and the library's own data types. It has not run against a real
vacuum yet: sign-in, LAN connection, commands and room names are unverified.

How it is deployed is described with the deployment's own configuration, not here.
