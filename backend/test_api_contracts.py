"""HTTP integration checks against the configured PostgreSQL test database."""
import asyncio
import unittest
from datetime import date
from io import BytesIO
from uuid import uuid4

import httpx
from openpyxl import load_workbook
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, engine
from app.core.security import create_token
from app.main import app
from app.models.admin import User
from app.models.branch import Branch
from app.models.crm import CRMDeal, ClientCommunication
from app.models.enums import SystemRoleEnum
from app.models.erp import Contract, RentalOrder
from app.models.fleet import Equipment
from app.models.forms import ClosingDocument


class ApiContractsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addAsyncCleanup(engine.dispose)
        async with AsyncSessionLocal() as db:
            self.assertEqual(await db.scalar(text("SELECT current_database()")), "buildingmachinedb")
            users = (await db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.id))).all()
            self.branch = next(u.branch_id for u in users if u.role == SystemRoleEnum.fleet_manager and u.branch_id)
            self.other_branch = await db.scalar(select(Branch.id).where(Branch.id != self.branch).limit(1))
        self.manager = self.headers(next(u for u in users if u.role == SystemRoleEnum.fleet_manager and u.branch_id == self.branch))
        self.admin = self.headers(next(u for u in users if u.role == SystemRoleEnum.admin))
        self.driver = self.headers(next(u for u in users if u.role == SystemRoleEnum.driver))
        self.lawyer = self.headers(next(u for u in users if u.role == SystemRoleEnum.lawyer))
        self.accountant = self.headers(next(u for u in users if u.role == SystemRoleEnum.accountant))
        self.marker = f"P02-{uuid4().hex[:10]}"
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )

    @staticmethod
    def headers(user):
        return {"Authorization": "Bearer " + create_token(str(user.id), user.role.value, user.branch_id)}

    async def request(self, method, path, status, *, headers=None, **kwargs):
        response = await self.client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        self.assertEqual(response.status_code, status, f"{method} {path}: {response.status_code}")
        return response

    async def test_json_and_multipart_contracts(self):
        health = await self.request("GET", "/health", 200)
        self.assertEqual(health.json()["database"], "connected")
        bootstrap = await self.request("GET", "/auth/bootstrap-status", 200)
        self.assertEqual(set(bootstrap.json()), {"bootstrapEnabled", "usersCount"})
        me = await self.request("GET", "/auth/me", 200, headers=self.admin)
        self.assertEqual(me.json()["user"]["role"], "admin")
        for path in ("/exchange/excel/import", "/files/upload"):
            response = await self.request("POST", path, 422, headers=self.admin,
                                          files={"file": ("sample.bin", b"sample")})
            self.assertEqual(response.json()["detail"][0]["loc"], ["body", "branch_id"])

    async def test_chat_access(self):
        url = "/chat/messages"
        await self.request("GET", url, 401)
        payload = {
            "branchId": self.branch, "senderName": "Integration test",
            "senderRole": "fleet_manager", "text": self.marker,
        }
        await self.request("POST", url, 403, headers=self.lawyer, json=payload)
        await self.request("GET", url, 403, headers=self.manager, params={"branch_id": self.other_branch})
        await self.request("POST", url, 403, headers=self.manager, json={**payload, "branchId": self.other_branch})
        driver = (await self.request("GET", "/auth/me", 200, headers=self.driver)).json()["user"]
        await self.request("POST", "/chat/confirm-work", 403, headers=self.driver,
                           json={"branchId": driver["branchId"], "type": "hours", "value": "8"})
        sent = (await self.request("POST", url, 201, headers=self.manager, json=payload)).json()
        messages = (await self.request("GET", url, 200, headers=self.manager)).json()
        self.assertTrue(all(message["branchId"] == self.branch for message in messages))
        self.assertIn(sent["id"], {message["id"] for message in messages})
        async with AsyncSessionLocal() as db:
            self.assertEqual((await db.get(ClientCommunication, sent["id"])).message_text, self.marker)

    async def test_excel_role_scope_and_import(self):
        url = "/exchange/excel/export"
        await self.request("GET", url, 400, headers=self.admin)
        params = {"scope": "fleet", "branch_id": self.branch}
        await self.request("GET", url, 403, headers=self.driver, params=params)
        await self.request("GET", url, 403, headers=self.manager, params={**params, "branch_id": self.other_branch})
        await self.request("GET", url, 403, headers=self.lawyer, params={"scope": "branches_summary"})
        shifts = await self.request("GET", url, 200, headers=self.lawyer,
                                    params={**params, "scope": "shifts"})
        with BytesIO(shifts.content) as data:
            shift_book = load_workbook(data)
            self.addCleanup(shift_book.close)
            self.assertNotIn("ЗП, ₽", [cell.value for cell in shift_book["Смены ЭСМ-7"][1]])
        exported = await self.request("GET", url, 200, headers=self.manager, params=params)
        self.assertEqual(exported.headers["content-type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        workbook = load_workbook(BytesIO(exported.content))
        self.addCleanup(workbook.close)
        self.assertEqual(workbook["Участок"]["B1"].value, self.branch)
        fleet = workbook["Парк техники"]
        self.assertNotIn("Прибыль, ₽", [cell.value for cell in fleet[1]])
        inventory = fleet["A2"].value
        fleet.delete_rows(3, fleet.max_row)
        fleet["F2"] = self.marker
        book = BytesIO()
        workbook.save(book)
        upload = {"file": ("p02.xlsx", book.getvalue())}
        data = {"branch_id": self.branch}
        await self.request("POST", "/exchange/excel/import", 403, headers=self.lawyer, data=data, files=upload)
        await self.request("POST", "/exchange/excel/import", 403, headers=self.manager,
                           data={"branch_id": self.other_branch}, files=upload)
        result = await self.request("POST", "/exchange/excel/import", 200, headers=self.manager, data=data, files=upload)
        self.assertEqual(result.json()["importedUnits"], 1)
        async with AsyncSessionLocal() as db:
            site = await db.scalar(select(Equipment.assigned_site).where(
                Equipment.branch_id == self.branch, Equipment.inventory_number == inventory,
            ))
            self.assertEqual(site, self.marker)

    async def create_deal(self, branch):
        response = await self.request("POST", "/crm/deals", 201, headers=self.admin, json={
            "branchId": branch, "clientName": self.marker, "contactPerson": "Integration test",
            "phone": "+70000000000", "equipmentType": "excavator", "hoursRequested": 4,
            "hourlyRateAgreed": 100, "siteAddress": self.marker, "manager": "Integration test",
        })
        return response.json()["id"]

    async def test_closing_documents_and_payment(self):
        deal = await self.create_deal(self.branch)
        other_deal = await self.create_deal(self.other_branch)
        today = date.today().isoformat()
        source = {
            "sourceType": "deal", "sourceId": deal, "periodStart": today, "periodEnd": today,
            "quantity": 2.5, "rateRub": 100, "workDescription": self.marker,
            "accountingSubject": "ooo_specialtech",
        }
        closing = {
            **source, "docDate": today, "actNumber": self.marker + "-ACT",
            "ks2Number": self.marker + "-KS2", "ks3Number": self.marker + "-KS3",
        }
        await self.request("POST", "/closing-docs/close-volume", 403, headers=self.lawyer, json=closing)
        await self.request("POST", "/closing-docs/close-volume", 403, headers=self.manager,
                           json={**closing, "sourceId": other_deal})
        closed = (await self.request("POST", "/closing-docs/close-volume", 201,
                                     headers=self.manager, json=closing)).json()
        self.assertEqual(closed["act"]["totalAmountRub"], 250)
        self.assertEqual(closed["ks3"]["number"], self.marker + "-KS3")
        await self.request("POST", "/closing-docs", 403, headers=self.manager,
                           json={**closed["act"], "sourceId": other_deal})
        await self.request("POST", "/closing-docs", 409, headers=self.admin,
                           json={**closed["act"], "sourceId": other_deal, "branchId": self.other_branch})
        await self.request("POST", "/closing-docs", 201, headers=self.manager, json=closed["act"])
        await self.request("GET", "/closing-docs", 403, headers=self.driver)
        await self.request("GET", "/closing-docs", 403, headers=self.manager, params={"branch_id": self.other_branch})
        own = (await self.request("GET", "/closing-docs", 200, headers=self.manager)).json()
        self.assertIn(closed["act"]["id"], {document["id"] for document in own})
        self.assertTrue(all(document["branchId"] == self.branch for document in own))
        await self.request("GET", f"/closing-docs/{closed['act']['id']}/render", 200, headers=self.lawyer)

        issued = (await self.request("POST", "/closing-docs/invoices/issue", 201, headers=self.manager,
                                     json={**source, "invoiceNumber": self.marker + "-INV", "invoiceDate": today})).json()
        payment = {"invoiceStatus": "paid", "paidAmountRub": 250}
        await self.request("PATCH", f"/closing-docs/invoices/deal/{deal}/status", 403,
                           headers=self.accountant, json=payment)
        paid = (await self.request("PATCH", f"/closing-docs/invoices/deal/{deal}/status", 200,
                                    headers=self.manager, json=payment)).json()
        self.assertEqual(paid["debtAmount"], 0)
        async with AsyncSessionLocal() as db:
            self.assertEqual((await db.get(ClosingDocument, issued["invoice"]["id"])).total_amount_rub, 250)
            self.assertEqual((await db.get(CRMDeal, deal)).paid_amount, 250)
            self.assertEqual((await db.get(CRMDeal, deal)).debt_amount, 0)

    async def test_legal_registry_permissions(self):
        payload = {
            "branchId": self.other_branch, "number": self.marker, "title": self.marker,
            "kind": "contract", "counterparty": "Integration test",
            "accountingSubject": "ooo_specialtech", "content": self.marker,
        }
        await self.request("GET", "/legal/documents", 403, headers=self.driver)
        await self.request("POST", "/legal/documents", 403, headers=self.accountant, json=payload)
        created = (await self.request("POST", "/legal/documents", 201, headers=self.lawyer, json=payload)).json()
        documents = (await self.request("GET", "/legal/documents", 200, headers=self.manager)).json()
        self.assertIn(created["id"], {document["id"] for document in documents})
        await self.request("PATCH", f"/legal/documents/{created['id']}", 403, headers=self.manager, json={"title": "Denied"})
        async with AsyncSessionLocal() as db:
            self.assertEqual((await db.get(Contract, created["id"])).title, self.marker)

    async def test_order_act(self):
        async with AsyncSessionLocal() as db:
            order = await db.scalar(select(RentalOrder).where(RentalOrder.branch_id == self.branch).order_by(RentalOrder.id))
        url = f"/rentals/orders/{order.id}/toggle-act"
        await self.request("PATCH", url, 403, headers=self.lawyer)
        changed = (await self.request("PATCH", url, 200, headers=self.manager)).json()
        restored = (await self.request("PATCH", url, 200, headers=self.manager)).json()
        self.assertNotEqual(changed["actSigned"], order.act_signed)
        self.assertEqual(restored["actSigned"], order.act_signed)
        signed = changed if changed["actSigned"] else restored
        self.assertTrue(signed["signedAt"].endswith("+00:00"))

    async def test_ai_branch_and_page_checks(self):
        await self.request("POST", "/ai/query", 403, headers=self.driver, json={"query": "P02"})
        await self.request("GET", "/ai/anomalies/active", 403, headers=self.lawyer)
        await self.request("GET", "/ai/anomalies/active", 200, headers=self.admin)
        await self.request("POST", "/chat/agent", 403, headers=self.manager,
                           json={"query": self.marker, "branchId": self.other_branch})
        workspace = (await self.request("GET", "/workspace/bootstrap", 200, headers=self.driver)).json()
        self.assertEqual(workspace["closingDocs"], [])
        self.assertEqual(workspace["legalDocuments"], [])
        self.assertEqual(workspace["legalHistory"], [])

    async def test_connection_probes_require_role_and_approved_url(self):
        requests = []

        async def answer_probe(reader, writer):
            try:
                request = await reader.readuntil(b"\r\n\r\n")
                request_line = request.splitlines()[0].decode("ascii")
                requests.append(request_line)
                if request_line == "HEAD /telemetry HTTP/1.1":
                    writer.write(b"HTTP/1.1 302 Found\r\nLocation: /redirected\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                else:
                    writer.write(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        server = await self.enterAsyncContext(await asyncio.start_server(answer_probe, "127.0.0.1", 0))
        port = server.sockets[0].getsockname()[1]
        base = f"http://localhost:{port}"
        settings = get_settings()
        for key, value in (
            ("onec_probe_urls", [f"{base}/onec"]),
            ("telemetry_probe_urls", [f"{base}/telemetry"]),
            ("allow_local_network_probes", False),
        ):
            self.addCleanup(setattr, settings, key, getattr(settings, key))
            setattr(settings, key, value)

        onec = "/integrations/1c/test-connection"
        onec_payload = {"subjectId": "ooo_specialtech", "odataUrl": f"{base}/onec"}
        telemetry = "/telemetry/test-connection"
        telemetry_payload = {
            "provider": "wialon_ips", "protocol": "rest_json",
            "endpointUrl": f"{base}/telemetry", "serverPort": port, "pollIntervalSec": 30,
        }
        await self.request("POST", onec, 401, json=onec_payload)
        await self.request("POST", onec, 403, headers=self.driver, json=onec_payload)
        await self.request("POST", telemetry, 403, headers=self.accountant, json=telemetry_payload)
        denied = await self.request("POST", onec, 200, headers=self.accountant, json=onec_payload)
        self.assertFalse(denied.json()["connected"])
        self.assertEqual(requests, [])

        settings.allow_local_network_probes = True
        await self.request("POST", telemetry, 400, headers=self.admin,
                           json={**telemetry_payload, "endpointUrl": f"{base}/onec"})
        denied = await self.request("POST", onec, 200, headers=self.accountant,
                                    json={**onec_payload, "odataUrl": f"{base}/telemetry"})
        self.assertFalse(denied.json()["connected"])
        self.assertEqual(requests, [])

        connected = await self.request("POST", onec, 200, headers=self.accountant, json=onec_payload)
        self.assertTrue(connected.json()["connected"])
        redirected = await self.request("POST", telemetry, 200, headers=self.admin, json=telemetry_payload)
        self.assertFalse(redirected.json()["connected"])
        self.assertIn("302", redirected.json()["message"])
        self.assertEqual(requests, ["HEAD /onec HTTP/1.1", "HEAD /telemetry HTTP/1.1"])

    async def test_chat_agent_uses_authorized_database_context(self):
        own_text = self.marker + "-own"
        foreign_text = self.marker + "-foreign"
        for branch, message in ((self.branch, own_text), (self.other_branch, foreign_text)):
            await self.request("POST", "/chat/messages", 201, headers=self.admin, json={
                "branchId": branch, "senderName": "Integration test",
                "senderRole": "admin", "text": message,
            })
        for query, expected_matches in ((own_text, True), (foreign_text, False)):
            response = await self.request("POST", "/chat/agent", 200, headers=self.manager, json={
                "query": query,
                "chatMessages": [{"text": foreign_text, "senderName": "Forged context"}],
                "llmConfig": {
                    "provider": "openai_compatible", "model": "integration-test", "timeoutSec": 0.1,
                },
            })
            self.assertEqual(response.json()["model"], "local-hybrid-search")
            self.assertEqual(bool(response.json()["data"]["matchedSources"]), expected_matches)

    async def test_shift_validation(self):
        cases = (
            ("POST", "/crm/deals/example/close-shift", {"date": date.today().isoformat(), "shiftSlot": 3, "hours": 8}, "shiftSlot"),
            ("PATCH", "/timesheets/shifts/example/moderate", {"workHours": 25}, "workHours"),
            ("POST", "/timesheets/ocr-shift", {"target": "invalid"}, "target"),
        )
        for method, path, payload, field in cases:
            with self.subTest(path=path):
                response = await self.request(method, path, 422, headers=self.admin, json=payload)
                self.assertEqual(response.json()["detail"][0]["loc"], ["body", field])
