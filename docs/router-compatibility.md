# Router compatibility check

## Device identified from the supplied photo

The pictured gateway is a **ZTE ZXHN F670L GPON ONT**. It is not the TP-Link/OpenWrt router originally proposed. We have not verified OpenWrt support for this exact device or a safe per-client traffic-control API on its current firmware. Do not flash firmware or apply `tc` commands to it based on the generic OpenWrt plan. Keep the label photo out of any public repository or demo because it contains Wi-Fi credentials and device identifiers.

A read-only HTTP request to this computer's default gateway returned the ZTE admin page. That only confirms local reachability; it does not provide a supported management API or authorize configuration changes. The website's passive Windows neighbor-cache view can show recently reachable LAN addresses, but it is not a router client list.

The `bandwidthx.openwrt` module and `demo.router_plan` script generate candidate class-update commands only. They do not contact or configure this ZTE device. For a real test, use a separate confirmed OpenWrt gateway on the two test clients' traffic path, or obtain a documented management API for the ZTE from the network administrator/ISP.

BandwidthX can only enforce a bandwidth allocation when the selected router is on the traffic path and exposes a safe, scriptable traffic-control interface. A brand name alone does not establish either condition.

## Information needed before changing a router

- Exact model and hardware revision from the device label.
- Firmware name and version (OpenWrt or the manufacturer's firmware).
- Whether the device is the internet gateway, a Wi-Fi access point, or another router behind the gateway.
- The interface or port carrying the controlled traffic, and the direction to shape first.
- Two authorized test devices behind the selected router, with stable addresses in an isolated test network.
- Whether `tc` and the necessary queueing disciplines are available, if using OpenWrt.

Do not assume traffic crosses a particular router until the topology is confirmed. A separate Wi-Fi access point may sit behind another device that acts as the internet gateway.

## Acceptance check for the first real network milestone

1. Confirm both test clients' traffic crosses the selected router.
2. Establish a 10 Mbps controlled bottleneck in one direction on an authorized, isolated network.
3. Measure both clients with competing traffic before any auction allocation.
4. Apply a bounded allocation for one 10-second lease, then measure throughput and latency again.
5. Verify that the controller restores baseline rates when the lease expires, even if the dashboard closes.
6. Stop the controller and verify the router returns to its documented original configuration.

Record actual measurements separately from requested and allocated Mbps. The current dry-run controller and website do not satisfy this check.

OpenWrt documents traffic shaping with Linux `tc` and SQM, but exact interface names, installed packages, and hardware throughput vary. See [OpenWrt SQM](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm), [SQM details](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm-details), and [an HTB example](https://openwrt.org/docs/guide-user/network/traffic-shaping/packet.scheduler.example2).
