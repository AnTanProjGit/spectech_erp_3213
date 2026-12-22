import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from openpyxl import load_workbook

from app.core.database import get_db
from app.core.security import get_current_user
from app.main import app
from app.models.enums import SystemRoleEnum


class ApiContractsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = AsyncMock()
        self.db.scalar.return_value = 0
        self.db.get.return_value = object()
        self.db.execute.return_value = SimpleNamespace(
            scalar_one=lambda: 1,
            scalar_one_or_none=lambda: None,
            scalars=lambda: SimpleNamespace(all=lambda: []),
        )

        async def database():
            return self.db

        async def current_user():
            return SimpleNamespace(
                id=1,
                role=SystemRoleEnum.admin,
                branch_id="branch-test",
                email="admin@example.com",
                full_name="Test Admin",
            )

        self.addCleanup(app.dependency_overrides.clear)
        app.dependency_overrides.update({get_db: database, get_current_user: current_user})
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )

    async def test_json_responses(self):
        health = await self.client.get("/api/v1/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["database"], "connected")

        bootstrap = await self.client.get("/api/v1/auth/bootstrap-status")
        self.assertEqual(bootstrap.status_code, 200)
        self.assertEqual(set(bootstrap.json()), {"bootstrapEnabled", "usersCount"})
        self.assertEqual(bootstrap.json()["usersCount"], 0)

        me = await self.client.get("/api/v1/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["fullName"], "Test Admin")
        self.assertIsNone(me.json()["policy"])

    async def test_excel_export_download(self):
        url = "/api/v1/exchange/excel/export"
        response = await self.client.get(url, params={"scope": "fleet", "branch_id": "branch-test"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["content-type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook["Участок"]["B1"].value, "branch-test")
        self.assertEqual((await self.client.get(url)).status_code, 400)

    async def test_multipart_branch_id_is_required(self):
        for path in ("/exchange/excel/import", "/files/upload"):
            with self.subTest(path=path):
                response = await self.client.post(
                    "/api/v1" + path, files={"file": ("sample.bin", b"sample")}
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"], ["body", "branch_id"])

    async def test_closing_document_responses(self):
        meta = {
            "branch_id": "branch-test",
            "number": "CRM-TEST",
            "client_name": "Test Client",
            "site_address": "Site",
            "equipment_name": "Equipment",
            "operator_name": "Operator",
        }
        payload = {
            "sourceType": "deal",
            "sourceId": "deal-test",
            "periodStart": "2026-12-01",
            "periodEnd": "2026-12-21",
            "quantity": 2.5,
            "rateRub": 99.99,
            "workDescription": "Test work",
            "accountingSubject": "ooo_specialtech",
        }

        async def save_document(db, document, *_):
            return document, None

        module = "app.api.v1.closing_docs"
        async def close_volume(**fields):
            return await self.client.post(
                "/api/v1/closing-docs/close-volume",
                json={
                    **payload, "docDate": "2026-12-21",
                    "actNumber": "ACT-1", "ks2Number": "KS2-1", **fields,
                },
            )

        with (
            patch(f"{module}._load_source_meta", return_value=meta),
            patch(f"{module}.sync_closing_doc_to_source_and_legal", side_effect=save_document),
        ):
            closed = await close_volume()
            self.assertEqual(closed.status_code, 201)
            documents = closed.json()
            self.assertEqual(documents["act"]["totalAmountRub"], 249.97)
            self.assertEqual(documents["ks2"]["kind"], "ks2")
            self.assertIsNone(documents["ks3"])
            self.assertIsNone(documents["notification"])

            with_ks3 = await close_volume(ks3Number="KS3-1")
            self.assertEqual(with_ks3.status_code, 201)
            self.assertEqual(with_ks3.json()["ks3"]["number"], "KS3-1")

            saved = await self.client.post("/api/v1/closing-docs", json=documents["act"])
            self.assertEqual(saved.status_code, 201)
            self.assertEqual(saved.json(), {"document": documents["act"], "notification": None})

            issued = await self.client.post(
                "/api/v1/closing-docs/invoices/issue",
                json={**payload, "invoiceNumber": "INV-1", "invoiceDate": "2026-12-21"},
            )
            self.assertEqual(issued.status_code, 201)
            self.assertEqual(issued.json()["invoice"]["invoiceStatus"], "issued")
            self.assertEqual(issued.json()["invoice"]["paidAmountRub"], 0)
            self.assertIsNone(issued.json()["notification"])

    async def test_invoice_payment_response(self):
        order = SimpleNamespace(
            branch_id="branch-test", order_number="ORDER-1",
            client_name="Test Client", deal_id=None, total_amount=249.97,
        )
        self.db.execute.side_effect = [
            SimpleNamespace(scalar_one_or_none=lambda: order),
            SimpleNamespace(scalar_one_or_none=lambda: SimpleNamespace(enabled=False)),
        ]
        url = "/api/v1/closing-docs/invoices/order/order-test/status"
        paid = await self.client.patch(url, json={"invoiceStatus": "paid", "paidAmountRub": 249.97})
        self.assertEqual(paid.status_code, 200)
        self.assertEqual(paid.json(), {
            "sourceType": "order",
            "sourceId": "order-test",
            "invoiceStatus": "paid",
            "paidAmount": 249.97,
            "debtAmount": 0.0,
            "notification": None,
        })
        self.db.commit.assert_awaited_once()

    async def test_deal_archive_response(self):
        with patch("app.api.v1.crm.apply_deal_retention_48h", return_value=(2, 1)):
            response = await self.client.post("/api/v1/crm/deals/archive-expired")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"archivedCount": 2, "revertedToActiveCount": 1})

    async def test_order_act_toggle_response(self):
        order = SimpleNamespace(id="order-test", branch_id="branch-test", act_signed=False)
        order_result = SimpleNamespace(scalar_one_or_none=lambda: order)
        settings_result = SimpleNamespace(scalar_one_or_none=lambda: SimpleNamespace(enabled=False))
        self.db.execute.side_effect = [order_result, settings_result, order_result, settings_result]
        url = "/api/v1/rentals/orders/order-test/toggle-act"

        signed = await self.client.patch(url)
        self.assertEqual(signed.status_code, 200)
        self.assertTrue(signed.json()["actSigned"])
        self.assertTrue(signed.json()["signedAt"].endswith("+00:00"))
        self.assertIsNone(signed.json()["notification"])

        revoked = await self.client.patch(url)
        self.assertEqual(revoked.status_code, 200)
        self.assertEqual(revoked.json(), {
            "id": "order-test", "actSigned": False, "signedAt": None, "notification": None,
        })

    async def test_shift_validation(self):
        requests = (
            ("POST", "/api/v1/crm/deals/deal-test/close-shift",
             {"date": "2026-12-21", "shiftSlot": 3, "hours": 8}, "shiftSlot"),
            ("PATCH", "/api/v1/timesheets/shifts/shift-test/moderate",
             {"workHours": 25}, "workHours"),
            ("POST", "/api/v1/timesheets/ocr-shift",
             {"target": "invalid"}, "target"),
        )
        for method, path, payload, field in requests:
            with self.subTest(path=path):
                response = await self.client.request(method, path, json=payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"], ["body", field])

        self.db.execute.assert_not_awaited()
