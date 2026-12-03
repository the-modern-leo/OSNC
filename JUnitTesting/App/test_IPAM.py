import re
import json
from copy import deepcopy
from urllib.parse import urlencode
from unittest.mock import patch
from tornado.testing import AsyncHTTPTestCase
from app import IPAMHandler,WebHandler

class TestIPAM(AsyncHTTPTestCase):
    def get_app(self):
        return WebHandler.app

    def test_load_IPAM_Main_Page(self):
        response = self.fetch("/IPAM")
        self.assertEqual(response.code, 200)
        headers = re.findall(r"<th\b[^>]*>\s*([^<]*?)\s*<", response.body.decode("utf-8"))
        for header in ("NETWORK ADDRESS", "COMMENTS", "PHYSICAL LOCATION", "SVI LOCATION", "TAGS"):
            with self.subTest(header=header):
                self.assertIn(header, headers)
        rows = re.findall(r"<tr\b[^>]*>.*?</tr>", response.body.decode("utf-8"), re.DOTALL)

        for network, kind in (("10.0.0.0/16", "Network Container"),
                              ("10.0.1.0/25", "Subnet")):
            with self.subTest(network=network):
                row = next((row for row in rows if f'>{network}</a>' in row), "")
                self.assertIn(f'title="{kind}"', row)
                self.assertIn(f'href="/IPAM/{network}"', row)

    def test_add_network_container(self):
        response = self.fetch("/IPAM", method="POST", body=urlencode({
            "network_container": "on",
            "ip_address": "10.20.30.0",
            "prefix_size": "24",
            "default_gateway": "10.20.30.1",
            "comments": "Test to make sure this works",
            "tags": "Testing,Testing 2",
            "physical_site": "Night City Datacenter",
            "SVI": "Vlan-100-CORE",
            "data_clasification": "DATA",
        }))
        self.assertEqual(response.code, 200)
        result = json.loads(response.body)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["ip_registered"], "10.20.30.0/24")

    def test_add_subnet_with_fhrp_backup_gateways(self):
        items = deepcopy(IPAMHandler.IPAM_MASTER_ITEMS)
        with patch.object(IPAMHandler, "IPAM_MASTER_ITEMS", items):
            response = self.fetch("/IPAM", method="POST", body=urlencode([
                ("ip_address", "10.20.30.0"),
                ("prefix_size", "24"),
                ("default_gateway", "10.20.30.1"),
                ("SVI", "VLAN-100-CORE"),
                ("fhrp", "on"),
                ("backup_gateway", "10.20.30.2"),
                ("backup_svi", "VLAN-100-CORE"),
                ("backup_gateway", "10.20.30.3"),
                ("backup_svi", "VLAN-200-MGMT"),
            ]))
            self.assertEqual(response.code, 200)
            self.assertEqual(json.loads(response.body)["status"], "success")

            page = self.fetch("/IPAM/10.20.30.0/24")
            self.assertEqual(page.code, 200)
            rows = re.findall(r"<tr\b[^>]*>.*?</tr>", page.body.decode("utf-8"), re.DOTALL)
            for ip, comment in (("10.20.30.2", "Backup Gateway 1_VLAN-100-CORE"),
                                ("10.20.30.3", "Backup Gateway 2_VLAN-200-MGMT")):
                with self.subTest(ip=ip):
                    row = next((row for row in rows if f">{ip}<" in row or f"{ip}</" in row), "")
                    self.assertIn(comment, row)
                    self.assertIn("Backup Gateway", row)

    def test_modify_network_container(self):
        items = deepcopy(IPAMHandler.IPAM_MASTER_ITEMS)
        with patch.object(IPAMHandler, "IPAM_MASTER_ITEMS", items):
            item = next(item for item in items if item["ip"] == "10.0.0.0/16")
            self.assertTrue(item["is_container"])
            self.assertEqual(item["tags"], ["corporate", "core"])

            response = self.fetch("/IPAM/10.0.0.0/16", method="PUT", body=urlencode({
                "comments": "Production Cluster A",
                "physical_site": "Night City Datacenter",
                "SVI": "VLAN-300",
                "tags": "Production",
            }))
            self.assertEqual(response.code, 200)

            page = self.fetch("/IPAM")
            self.assertEqual(page.code, 200)
            rows = re.findall(r"<tr\b[^>]*>.*?</tr>", page.body.decode("utf-8"), re.DOTALL)
            row = next((row for row in rows if '>10.0.0.0/16</a>' in row), "")
            self.assertIn('title="Network Container"', row)
            for value in ("Production Cluster A", "Night City Datacenter", "VLAN-300", "Production"):
                with self.subTest(value=value):
                    self.assertIn(value, row)
            self.assertNotIn("corporate", row)
            self.assertNotIn("core", row)
            self.assertEqual(item["comments"], "Production Cluster A")
            self.assertEqual(item["location"], "Night City Datacenter")
            self.assertEqual(item["svi"], "VLAN-300")
            self.assertEqual(item["tags"], ["Production"])