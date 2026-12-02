# Ethernet Interface Design Description (IDD)

This registry covers the default network listeners exposed by libSDRForge's
transport server. Importing the Python library does not start these services.

## Port registry

| Port | Default endpoint | Owner | Transport | Role | Verification |
| ---: | --- | --- | --- | --- | --- |
| 5570 | `http://127.0.0.1:5570` | REST control server | TCP, HTTP and JSON | Receiver control, health, and available radio data under `/v1`. | [REST server tests](../tests/test_rest_control_server.py) |
| 4532 | `127.0.0.1:4532` | Rigctl server | TCP, Hamlib rigctl text | Receiver tuning and control through the supported rigctl commands. | [Rigctl server tests](../tests/test_rigctl_server.py) |
| 5571 | `tcp://127.0.0.1:5571` | ZeroMQ telemetry publisher | TCP, ZeroMQ PUB/SUB | Asynchronous telemetry. Subscribers connect to the publisher. | [Publisher tests](../tests/test_zmq_telemetry_publisher.py) |

The [live server](../examples/live_transport_server.py) binds REST and rigctl
to loopback. Use `--rest-port`, `--rigctl-port`, and `--zmq-endpoint` to
override the respective defaults. The optional binary spectrum publisher
takes a caller-supplied endpoint and has no assigned default port.

REST and rigctl share the receiver's state. See the [transport contract](dual_transport_api.md)
for routes, telemetry framing, and receiver lifecycle. The [component tests](../component_test/README.md)
document how to exercise the transports with a synthetic receiver.
Port 4532 is also conventionally used by other rigctl servers such as SDR++.
Choose separate ports when running both on the same host.
