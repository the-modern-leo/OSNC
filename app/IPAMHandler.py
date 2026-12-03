from tornado.web import RequestHandler
import ipaddress

# Master pool of every known subnet in the mock network. Nested subnets are
# included so the drill-down "subnets within this range" feature has data
# to display for demonstration purposes.
IPAM_MASTER_ITEMS = [
    {"ip": "10.0.0.0/16", "comments": "Corporate Backbone", "location": "Arasaka Tower", "SVI": "VLAN-000-CORE", "is_container": True, "tags": ["corporate", "core"]},
    {"ip": "10.0.1.0/24", "comments": "Production Cluster A", "location": "Arasaka Tower", "SVI": "VLAN-100-CORE", "is_container": True, "tags": ["production"]},
    {"ip": "10.0.1.0/25", "comments": "Production Cluster A - Segment 1", "location": "Arasaka Tower", "SVI": "VLAN-100-CORE", "is_container": False, "tags": ["production", "segment-1"]},
    {"ip": "10.0.1.128/25", "comments": "Production Cluster A - Segment 2", "location": "Arasaka Tower", "SVI": "VLAN-100-CORE", "is_container": False, "tags": ["production", "segment-2"]},
    {"ip": "192.168.50.0/24", "comments": "Management Subnet", "location": "Night City Datacenter", "SVI": "VLAN-200-MGMT", "is_container": False, "tags": ["management"]},
    {"ip": "172.16.0.0/16", "comments": "Guest Access Layer", "location": "Watson District", "SVI": "VLAN-300-PROD", "is_container": True, "tags": ["guest"]},
    {"ip": "172.16.1.0/24", "comments": "Guest Access - Zone 1", "location": "Watson District", "SVI": "VLAN-300-PROD", "is_container": False, "tags": ["guest", "zone-1"]},
    {"ip": "172.16.2.0/24", "comments": "Guest Access - Zone 2", "location": "Watson District", "SVI": "VLAN-300-PROD", "is_container": False, "tags": ["guest", "zone-2"]},
    {"ip": "10.10.10.0/30", "comments": "P2P Link to Badlands", "location": "Badlands Hub", "SVI": "VLAN-400-SVI", "is_container": False, "tags": ["p2p"]},
    {"ip": "10.255.0.1/32", "comments": "Loopback Interconnect", "location": "Westbrook Node", "SVI": "VLAN-100-CORE", "is_container": False, "tags": []}
]

physical_sites = ["Night City Datacenter", "Badlands Hub", "Watson District", "Westbrook Node", "Arasaka Tower"]
SVIs = ["VLAN-100-CORE", "VLAN-200-MGMT", "VLAN-300-PROD", "VLAN-400-SVI"]
data_clasifications = ["DATA", "VOIP", "VIDEO", "MANAGEMENT", "SECURITY"]

class IPAMDetailsHandler(RequestHandler):
    def get(self, network, prefix):
        parent_network = f"{network}/{prefix}"
        parent_item = None
        is_ip_view = False
        items = []
        try:
            parent_net = ipaddress.ip_network(parent_network, strict=False)
        except ValueError:
            parent_net = None

        if parent_net is not None:
            # Check if this specific network is a leaf subnet
            parent_item = next((i for i in IPAM_MASTER_ITEMS if i["ip"] == parent_network), None)
            
            if parent_item and not parent_item.get('is_container', False):
                is_ip_view = True
                # Populate with all IPs in the subnet
                backup_gateways = {gateway["ip"]: (index, gateway["SVI"])
                                   for index, gateway in enumerate(parent_item.get("backup_gateways", []))}
                for ip in parent_net:
                    ip_str = str(ip)
                    if ip_str in backup_gateways:
                        index, SVI = backup_gateways[ip_str]
                        comment = f"Backup Gateway {index + 1}_{SVI}"
                        items.append({"ip": ip_str, "comments": comment, "tags": ["Backup Gateway"]})
                        continue
                    # Thematic mock comments
                    if ip_str == str(parent_net.network_address):
                        comment = "NETWORK_IDENTIFIER"
                    elif ip_str == str(parent_net.broadcast_address):
                        comment = "BROADCAST_SECTOR"
                    elif ip_str.endswith('.1'):
                        comment = "DEFAULT_GATEWAY"
                    else:
                        comment = "ACTIVE_NODE" if int(ip_str.split('.')[-1]) % 7 == 0 else "UNALLOCATED_SLOT"
                    
                    tags = [comment.lower()] if comment != "UNALLOCATED_SLOT" else []
                    items.append({"ip": ip_str, "comments": comment, "tags": tags})
            else:
                # Drill-down into nested subnets
                for item in IPAM_MASTER_ITEMS:
                    try:
                        candidate_net = ipaddress.ip_network(item["ip"], strict=False)
                    except ValueError:
                        continue
                    if candidate_net == parent_net:
                        continue
                    if candidate_net.subnet_of(parent_net):
                        items.append(item)

        self.render("IPAMHomePage.html", title="IPAM", items=items,
                    physical_sites=physical_sites,
                    SVIs=SVIs,
                    data_clasifications=data_clasifications,
                    parent_network=parent_network,
                    parent_item=parent_item,
                    is_ip_view=is_ip_view)

    def put(self, network, prefix):
        key = f"{network}/{prefix}"
        item = next((i for i in IPAM_MASTER_ITEMS if i["ip"] == key), None)
        if item is None:
            self.set_status(404)
            self.write({"status": "error", "message": "NODE NOT FOUND IN IPAM REGISTRY"})
            return

        tags_argument = self.get_argument("tags", None)
        item["comments"] = self.get_argument("comments", item["comments"])
        if tags_argument is not None:
            item["tags"] = [tag.strip() for tag in tags_argument.split(",") if tag.strip()]
        item["location"] = self.get_argument("physical_site", item["location"])
        item["SVI"] = self.get_argument("SVI", self.get_argument("SVI", item["SVI"]))
        item["subnet_type"] = self.get_argument("subnet_type", item.get("subnet_type", "N/A"))

        if item.get("is_container"):
            try:
                new_net = ipaddress.ip_network(f"{network}/{self.get_argument('prefix_size', prefix)}", strict=False)
            except ValueError:
                self.set_status(400)
                self.write({"status": "error", "message": "VALIDATION FAILED: INVALID PREFIX SIZE"})
                return
            if new_net != ipaddress.ip_network(item["ip"], strict=False):
                for other in IPAM_MASTER_ITEMS:
                    if other is item or not other.get("is_container"):
                        continue
                    if ipaddress.ip_network(other["ip"], strict=False).overlaps(new_net):
                        self.set_status(409)
                        self.write({"status": "error",
                                    "message": f"PREFIX OVERLAPS NETWORK CONTAINER {other['ip']}. ADJUST THAT CONTAINER FIRST."})
                        return
            item["ip"] = str(new_net)
        else:
            gateways = []
            if self.get_argument("fhrp", "off") == "on":
                for gateway, SVI in zip(self.get_arguments("backup_gateway"), self.get_arguments("backup_SVI")):
                    try:
                        ipaddress.ip_address(gateway)
                    except ValueError:
                        continue
                    gateways.append({"ip": gateway, "SVI": SVI})
            item["backup_gateways"] = gateways

        self.write({
            "status": "success",
            "message": "SYSTEM NOTIFICATION: NODE CONFIGURATION UPDATED",
            "ip_registered": item["ip"]
        })

class IPAMHandler(RequestHandler):
    def get(self):
        self.render("IPAMHomePage.html", title="IPAM", items=IPAM_MASTER_ITEMS,
                    physical_sites=physical_sites,
                    SVIs=SVIs,
                    data_clasifications=data_clasifications,
                    parent_network=None,
                    parent_item=None,
                    is_ip_view=False)

    def post(self):
        # Extract fields from the request
        network_container = self.get_argument("network_container", "off")
        ip_address = self.get_argument("ip_address", "")
        comments = self.get_argument("comments", "")
        tags = [tag.strip() for tag in self.get_argument("tags", "").split(",") if tag.strip()]
        physical_site = self.get_argument("physical_site", "N/A")
        SVI = self.get_argument("SVI", "N/A")
        subnet_type = self.get_argument("subnet_type", "N/A")
        prefix_size = self.get_argument("prefix_size", "24")
        default_gateway = self.get_argument("default_gateway", "N/A")
        fhrp = self.get_argument("fhrp", "off")
        backup_gateways = self.get_arguments("backup_gateway")
        backup_SVIs = self.get_arguments("backup_SVI")
        
        # Derived network fields from frontend
        network_address = self.get_argument("network_address", "N/A")
        subnet_mask = self.get_argument("subnet_mask", "N/A")
        wildcard_mask = self.get_argument("wildcard_mask", "N/A")
        ip_class = self.get_argument("ip_class", "N/A")
        in_addr_arpa = self.get_argument("in_addr_arpa", "N/A")
        ipv4_mapped = self.get_argument("ipv4_mapped", "N/A")
        six_to_four_prefix = self.get_argument("six_to_four_prefix", "N/A")

        # Validate that the provided IP address is well-formed
        try:
            ipaddress.ip_address(ip_address)
        except ValueError:
            self.set_status(400)
            self.write({
                "status": "error",
                "message": "VALIDATION FAILED: INVALID IP ADDRESS FORMAT DETECTED"
            })
            return

        if network_container != "on":
            subnet_key = str(ipaddress.ip_network(f"{ip_address}/{prefix_size}", strict=False))
            gateways = []
            if fhrp == "on":
                for gateway, SVI in zip(backup_gateways, backup_SVIs):
                    try:
                        ipaddress.ip_address(gateway)
                    except ValueError:
                        continue
                    gateways.append({"ip": gateway, "SVI": SVI})
            IPAM_MASTER_ITEMS[:] = [item for item in IPAM_MASTER_ITEMS if item["ip"] != subnet_key]
            IPAM_MASTER_ITEMS.append({"ip": subnet_key, "comments": comments, "location": physical_site,
                                      "SVI": SVI, "is_container": False, "tags": tags,
                                      "backup_gateways": gateways})

        # Simulate processing - log to console with Cyberpunk flavor
        print("-" * 40)
        print(">> INCOMING CONNECTION: IPAM_ADD_SERVICE")
        print(f">> DATA PACKET RECEIVED:")
        print(f"   - TARGET IP: {ip_address}/{prefix_size}")
        print(f"   - NET ADDRESS: {network_address}")
        print(f"   - SUBNET MASK: {subnet_mask}")
        print(f"   - WILDCARD: {wildcard_mask}")
        print(f"   - IP CLASS: {ip_class}")
        print(f"   - CONTAINER MODE: {network_container.upper()}")
        print(f"   - DEFAULT GATEWAY: {default_gateway}")
        print(f"   - PHYSICAL LOC: {physical_site}")
        print(f"   - VIRTUAL LOC: {SVI}")
        print(f"   - CLASS: {subnet_type}")
        print(f"   - IN-ADDR.ARPA: {in_addr_arpa}")
        print(f"   - IPV4 MAPPED: {ipv4_mapped}")
        print(f"   - 6TO4 PREFIX: {six_to_four_prefix}")
        print(f"   - ENCRYPTION NOTES: {comments if comments else 'NONE'}")
        print(f"   - TAGS: {', '.join(tags) if tags else 'NONE'}")
        print(">> STATUS: SYNCING WITH ARASAKA MAINFRAME...")
        print(">> RESULT: NODE INITIALIZED SUCCESSFULLY")
        print("-" * 40)

        # Return JSON response to the AJAX caller
        self.write({
            "status": "success",
            "message": "SYSTEM NOTIFICATION: NEW NODE DETECTED AND REGISTERED",
            "ip_registered": f"{ip_address}/{prefix_size}"
        })