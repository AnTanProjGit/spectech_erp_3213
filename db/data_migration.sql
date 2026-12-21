-- ============================================================================
-- SPECIALTECH AI ERP — ПОЛНАЯ МИГРАЦИЯ НАЧАЛЬНЫХ ДАННЫХ (PostgreSQL 15+ / 17+)
-- Версия: 2.3.0 (FLOAT + целочисленные ID вместо UUID) (Совместимо со схемой db/schema.sql v2.1.0 — 12 схем, 56 таблиц)
-- Порядок выполнения:
--   psql -U postgres -d buildingmachinedb -f db/schema.sql
--   psql -U postgres -d buildingmachinedb -f db/data_migration.sql
-- ============================================================================

BEGIN;

-- ----------------------------------------------------------------------------
-- 0. ИДЕМПОТЕНТНАЯ ОЧИСТКА ВСЕХ 56 ТАБЛИЦ
-- ----------------------------------------------------------------------------
TRUNCATE TABLE
    meta.table_registry,
    meta.system_admin_config,
    meta.role_access_policies,
    meta.users,
    rag.retrieval_logs,
    rag.document_chunks,
    rag.knowledge_documents,
    audit.fuel_audit_logs,
    audit.anomaly_alerts,
    forms.work_act_items,
    forms.closing_documents,
    forms.waybills,
    forms.shift_reports,
    erp.status_notifications,
    erp.status_notification_settings,
    erp.onec_sync_logs,
    erp.cost_allocations_monthly,
    erp.rental_orders,
    erp.legal_history,
    erp.legal_disputes,
    erp.contracts,
    erp.accounting_subjects,
    crm.max_customer_bot_configs,
    crm.deal_confirmations,
    crm.client_communications,
    crm.deal_stage_history,
    crm.deal_shift_logs,
    crm.deals,
    subrent.subrent_settlements,
    subrent.subrent_shifts,
    subrent.subrent_equipment,
    subrent.subrent_contracts,
    subrent.private_contractors,
    driver.driver_payroll_monthly,
    driver.driver_card_transactions,
    driver.driver_cards,
    driver.driver_timesheet_days,
    driver.driver_equipment_bindings,
    driver.drivers,
    maintenance.spare_parts_usage,
    maintenance.maintenance_logs,
    maintenance.service_schedules,
    fleet.equipment_telemetry_bindings,
    fleet.equipment_telemetry_daily,
    fleet.equipment_tariffs,
    fleet.equipment,
    fleet.equipment_categories,
    customer.client_balances_monthly,
    customer.construction_sites,
    customer.client_contacts,
    customer.clients,
    branch.branch_period_ledgers,
    branch.branch_overhead_details,
    branch.branch_fixed_overheads,
    branch.branch_document_flows,
    branch.branches
RESTART IDENTITY CASCADE;

-- ----------------------------------------------------------------------------
-- 1. УЧАСТКИ, ДОКУМЕНТОПОТОКИ, ПОСТОЯННЫЕ РАСХОДЫ И ПЕРИОДЫ (branch)
-- ----------------------------------------------------------------------------
INSERT INTO branch.branches (
    id, code, name, city, is_headquarters, fleet_manager_name, fleet_manager_phone,
    chief_mechanic_name, chief_mechanic_phone, base_address, regular_clients
) VALUES
    ('branch-hq', 'MSK', 'Главный парк (Москва и МО)', 'Москва и МО', TRUE,
     'Орлов П. С.', '+7 (495) 700-12-01', 'Григорьев А. Н.', '+7 (495) 700-12-08',
     'МО, г. Дзержинский, ул. Энергетиков, д. 14',
     ARRAY['ООО «Монолит-Строй»', 'АО «Автодор-Инвест»', 'ООО «ГрандСтройИнвест»', 'ООО «ДорСтройХолдинг»', 'ГК «Пионер Развитие»']),
    ('branch-kzn', 'KZN', 'Филиал «Поволжье» (Казань)', 'г. Казань и РТ', FALSE,
     'Волков И. А.', '+7 (843) 290-45-18', 'Зарипов Р. Ф.', '+7 (843) 290-45-24',
     'г. Казань, ул. Техническая, д. 52, база №2',
     ARRAY['ООО «ТатСтройМост»', 'АО «КазаньПромИнвест»', 'ООО «ВолгаДорСервис»', 'ООО «Иннополис-Строй»']);

INSERT INTO branch.branch_document_flows (
    branch_id, isolated_streams, isolate_crm_and_erp, order_prefix, waybill_prefix,
    shift_prefix, act_prefix, onec_department_code, default_1c_subject
) VALUES
    ('branch-hq', TRUE, TRUE, 'RO-MSK-', 'ПЛ-МСК-', 'SH-MSK-', 'КС2-МСК-', 'ПОДР-МСК-01', 'ooo_specialtech'),
    ('branch-kzn', TRUE, TRUE, 'RO-KZN-', 'ПЛ-КЗН-', 'SH-KZN-', 'КС2-КЗН-', 'ПОДР-КЗН-02', 'ooo_specialtech');

INSERT INTO branch.branch_fixed_overheads (id, branch_id, category, name, monthly_amount_rub, note) VALUES
    ('ovh-sal-hq', 'branch-hq', 'office_itr_salary', 'Зарплата офис и ИТР (Fleet Manager, ИТР, бухгалтерия)', 400000, 'Без водителей и слесарей ремонта'),
    ('ovh-aho-hq', 'branch-hq', 'aho', 'Аренда офиса, бытовки, канцелярия и оргтехника', 185000, NULL),
    ('ovh-leasing-hq', 'branch-hq', 'leasing', 'Лизинг спецтехники и автопарка', 320000, NULL),
    ('ovh-taxes-hq', 'branch-hq', 'taxes', 'Налоги и обязательные сборы участка', 115000, NULL),
    ('ovh-oth-hq', 'branch-hq', 'other', 'Охрана, предрейсовый медик и ПО/ГЛОНАСС', 85000, NULL),
    ('ovh-sal-kzn', 'branch-kzn', 'office_itr_salary', 'Зарплата офис и ИТР (Fleet Manager, ИТР, бухгалтерия)', 255000, 'Без водителей и слесарей ремонта'),
    ('ovh-aho-kzn', 'branch-kzn', 'aho', 'Аренда офиса, бытовки, канцелярия и оргтехника', 95000, NULL),
    ('ovh-leasing-kzn', 'branch-kzn', 'leasing', 'Лизинг спецтехники филиала', 180000, NULL),
    ('ovh-taxes-kzn', 'branch-kzn', 'taxes', 'Налоги и сборы филиала', 65000, NULL),
    ('ovh-oth-kzn', 'branch-kzn', 'other', 'Охрана, медик и ГЛОНАСС', 45000, NULL);

INSERT INTO branch.branch_overhead_details (id, overhead_item_id, title, basis, amount_rub) VALUES
    ('ovh-det-1', 'ovh-sal-hq', 'ФОТ руководителя участка, диспетчера и механика', 'Штатное расписание MSK', 400000),
    ('ovh-det-2', 'ovh-leasing-hq', 'Ежемесячный лизинг EXC-14, DMP-04, EXC-19', 'Графики ЛК СпецТехЛизинг', 320000),
    ('ovh-det-3', 'ovh-sal-kzn', 'ФОТ руководителя и инженера филиала KZN', 'Штатное расписание KZN', 255000),
    ('ovh-det-4', 'ovh-leasing-kzn', 'Ежемесячный лизинг KZN-DMP-01', 'График ЛК СпецТехЛизинг', 180000);

INSERT INTO branch.branch_period_ledgers (branch_id, period_month, period_year, status, planned_revenue_rub) VALUES
    ('branch-hq', 10, 2026, 'closed', 5200000),
    ('branch-hq', 11, 2026, 'open', 5500000),
    ('branch-kzn', 10, 2026, 'closed', 2250000),
    ('branch-kzn', 11, 2026, 'open', 2450000);

-- ----------------------------------------------------------------------------
-- 2. ЗАКАЗЧИКИ, КОНТАКТЫ, ОБЪЕКТЫ И БАЛАНСЫ (customer — 13 клиентов)
-- ----------------------------------------------------------------------------
INSERT INTO customer.clients (
    id, primary_branch_id, client_type, name, full_name, opf, inn, kpp, ogrn,
    legal_address, director, bank_name, bik, checking_account, corr_account,
    email, phone, credit_limit, current_debt, reliability_score, is_regular_max, notes
) VALUES
    (1, 'branch-hq', 'legal_entity', 'ООО «Монолит-Строй»',
     'Общество с ограниченной ответственностью «Монолит-Строй»', 'ООО', '7713998877', '771301001', '1187746990112',
     '127474, г. Москва, Дмитровское ш., д. 82, стр. 3, оф. 405', 'Захаров Роман Олегович',
     'ПАО «Столичный ПромБанк» г. Москва', '044525888', '40702810100000054321', '30101810200000000888',
     'docs@monolit-demo.ru', '+7 (495) 781-44-12', 3000000, 240000, 92, TRUE, 'Ключевой заказчик MSK'),
    (2, 'branch-hq', 'legal_entity', 'АО «Автодор-Инвест»',
     'Акционерное общество «Автодор-Инвест»', 'АО', '7705412890', '770501001', '1157746321890',
     '115054, г. Москва, Павелецкая пл., д. 2, стр. 1', 'Степанов Илья Борисович',
     'АО «Восточно-Столичный Банк» г. Москва', '044525999', '40702810300000019284', '30101810400000000999',
     'edo@avtodor-invest-demo.ru', '+7 (495) 912-30-00', 5000000, 0, 98, TRUE, 'Работа через ЭДО без просрочек'),
    (3, 'branch-hq', 'legal_entity', 'ООО «ГрандСтройИнвест»',
     'Общество с ограниченной ответственностью «ГрандСтройИнвест»', 'ООО', '7728887766', '772801001', '1177746554433',
     '117342, г. Москва, ул. Профсоюзная, д. 76, корп. 2, эт. 5', 'Морозов А. В.',
     'ПАО «Столичный ПромБанк» г. Москва', '044525888', '40702810800000077215', '30101810200000000888',
     'buh@grandstroy-demo.ru', '+7 (916) 334-11-88', 2000000, 580000, 68, TRUE, 'Имеется просроченная ДЗ и спор по простою'),
    (4, 'branch-hq', 'legal_entity', 'ООО «ДорСтройХолдинг»',
     'Общество с ограниченной ответственностью «ДорСтройХолдинг»', 'ООО', '7721643091', '772101001', '1197746110482',
     '109428, г. Москва, Рязанский пр-т, д. 24, корп. 1', 'Воронов Андрей Викторович',
     'АО «Деловой Кредит» г. Москва', '044525411', '40702810500000033490', '30101810100000000411',
     'contract@dorstroy-demo.ru', '+7 (926) 450-20-10', 2500000, 0, 88, TRUE, NULL),
    (5, 'branch-hq', 'legal_entity', 'ГК «Пионер Развитие»',
     'Группа компаний «Пионер Развитие» (ООО «Пионер Развитие»)', 'ГК (ООО)', '7715809234', '771501001', '1167746809120',
     '127282, г. Москва, ул. Полярная, д. 25, эт. 4', 'Беляева Марина Игоревна',
     'АО «Восточно-Столичный Банк» г. Москва', '044525999', '40702810200000061209', '30101810400000000999',
     'tender@pioner-demo.ru', '+7 (495) 604-89-11', 2500000, 0, 90, TRUE, NULL),
    (6, 'branch-hq', 'legal_entity', 'ООО «НерудТранс»',
     'Общество с ограниченной ответственностью «НерудТранс»', 'ООО', '5004031982', '500401001', '1185024009145',
     '143600, МО, г. Волоколамск, Рижское ш., д. 9', 'Григорьев С. М.',
     'ПАО «Столичный ПромБанк» г. Москва', '044525888', '40702810900000041822', '30101810200000000888',
     'logist@nerudtrans-demo.ru', '+7 (496) 362-18-40', 2000000, 125200, 84, FALSE, 'Карьерные перевозки'),
    (7, 'branch-hq', 'legal_entity', 'ООО «ТрансСтройСеть»',
     'Общество с ограниченной ответственностью «ТрансСтройСеть»', 'ООО', '5047218940', '504701001', '1205000041288',
     '141400, МО, г. Химки, Вашутинское ш., д. 18', 'Алексеев Денис Константинович',
     'АО «Деловой Кредит» г. Москва', '044525411', '40702810700000050193', '30101810100000000411',
     'info@transstroyset-demo.ru', '+7 (903) 712-40-55', 1500000, 0, 82, FALSE, NULL),
    (8, 'branch-hq', 'legal_entity', 'ООО «ИнфраИнжиниринг»',
     'Общество с ограниченной ответственностью «ИнфраИнжиниринг»', 'ООО', '5027319044', '502701001', '1215000019874',
     '140054, МО, г. Котельники, Дзержинское ш., д. 7', 'Марков Юрий Павлович',
     'АО «Восточно-Столичный Банк» г. Москва', '044525999', '40702810100000088920', '30101810400000000999',
     'pto@infrainzh-demo.ru', '+7 (495) 332-90-88', 1500000, 0, 85, FALSE, NULL),
    (9, 'branch-kzn', 'legal_entity', 'ООО «ТатСтройМост»',
     'Общество с ограниченной ответственностью «ТатСтройМост»', 'ООО', '1655998877', '165501001', '1161690887766',
     '420107, г. Казань, ул. Спартаковская, д. 119, оф. 210', 'Халиуллин Марат Рамилевич',
     'ПАО «Камский КоммерцБанк» г. Казань', '049205666', '40702810400000066554', '30101810500000000666',
     'office@tatstroymost-demo.ru', '+7 (843) 518-22-40', 4000000, 0, 96, TRUE, 'Ключевой заказчик KZN на М-12'),
    (10, 'branch-kzn', 'legal_entity', 'АО «КазаньПромИнвест»',
     'Акционерное общество «КазаньПромИнвест»', 'АО', '1660776655', '166001001', '1141690112233',
     '420061, г. Казань, ул. Ершова, д. 31А, оф. 12', 'Садыков Р. К.',
     'ПАО «Камский КоммерцБанк» г. Казань', '049205666', '40702810600000090211', '30101810500000000666',
     'fin@kazanprominvest-demo.ru', '+7 (843) 224-11-90', 2500000, 195000, 74, TRUE, 'Имеется претензия СПР-КЗН-2026/002'),
    (11, 'branch-kzn', 'legal_entity', 'ООО «ВолгаДорСервис»',
     'Общество с ограниченной ответственностью «ВолгаДорСервис»', 'ООО', '1658194022', '165801001', '1191690034811',
     '420095, г. Казань, ул. Восстания, д. 100, оф. 308', 'Егоров Сергей Анатольевич',
     'Поволжский филиал АО «Восточно-Столичный Банк»', '049205777', '40702810200000031405', '30101810600000000777',
     'snab@volgador-demo.ru', '+7 (917) 881-44-09', 2000000, 0, 89, TRUE, NULL),
    (12, 'branch-kzn', 'legal_entity', 'ООО «Иннополис-Строй»',
     'Общество с ограниченной ответственностью «Иннополис-Строй»', 'ООО', '1615014892', '161501001', '1201600049120',
     '420500, РТ, г. Иннополис, ул. Университетская, д. 7', 'Закиров Тимур Наилевич',
     'Поволжский филиал АО «Восточно-Столичный Банк»', '049205777', '40702810500000044812', '30101810600000000777',
     'docs@innostroy-demo.ru', '+7 (843) 202-34-15', 2200000, 0, 93, TRUE, NULL),
    (13, 'branch-kzn', 'individual', 'Ахметов И. Р. (Частный заказ)',
     'Ахметов Ильдар Рашидович (Физическое лицо)', 'ФЛ', '165912408911', NULL, NULL,
     'РТ, г. Казань, пос. Салмачи, ул. Центральная, уч. 18', 'Ахметов Ильдар Рашидович',
     'Оплата СБП / Карта физ. лица (чек 54-ФЗ)', NULL, 'СБП +7 (987) 210-77-31', NULL,
     'akhmetov.ir@client-demo.ru', '+7 (987) 210-77-31', 200000, 0, 85, FALSE, 'Маршрутизация через ИП «SpecialTechnica» (УСН)');

INSERT INTO customer.client_contacts (client_id, full_name, role_title, phone, max_user_id, is_primary) VALUES
    (1, 'Захаров Роман Олегович', 'Руководитель проекта', '+7 (495) 781-44-12', 'max_cli_monolit', TRUE),
    (2, 'Степанов Илья Борисович', 'Начальник участка М-3', '+7 (495) 912-30-00', 'max_cli_avtodor', TRUE),
    (3, 'Карпов Геннадий Сергеевич', 'Главный инженер', '+7 (916) 334-11-88', 'max_cli_grand', TRUE),
    (9, 'Халиуллин Марат Рашидович', 'Директор / Заказчик', '+7 (843) 518-22-40', 'max_cli_tatmost', TRUE),
    (10, 'Нуриев Рустем Фаритович', 'Начальник ПТО', '+7 (843) 224-11-90', 'max_cli_kzn_prom', TRUE);

INSERT INTO customer.construction_sites (
    id, branch_id, client_id, name, address, geo_lat, geo_lng, geofence_radius_m,
    site_manager_name, site_manager_phone, requires_pass_system
) VALUES
    (1, 'branch-hq', 1,
     'ЖК «Северный квартал»', 'Москва, Дмитровское шоссе, вл. 82', 55.86421, 37.54218, 300, 'Захаров Р. О.', '+7 (495) 781-44-12', TRUE),
    (2, 'branch-hq', 2,
     'Мостовой переход р. Десна (М-3)', 'Калужская область, мостовой переход р. Десна', 55.4921, 37.3389, 400, 'Степанов И. Б.', '+7 (495) 912-30-00', TRUE),
    (3, 'branch-hq', 3,
     'Складской комплекс «Внуково» / ТРЦ «Плаза»', 'Москва, пос. Московский, ТРЦ «Плаза»', 55.6054, 37.3491, 250, 'Карпов Г. С.', '+7 (916) 334-11-88', FALSE),
    (4, 'branch-hq', 6,
     'Песчаный карьер «Волоколамский»', 'МО, Волоколамский р-н, карьер «Волоколамский»', 56.0124, 35.9612, 600, 'Диспетчер карьера', '+7 (496) 362-18-40', FALSE),
    (5, 'branch-kzn', 9,
     'Трасса М-12 (обход Казани, км 74)', 'г. Казань, трасса М-12, км 74', 55.6894, 49.2415, 500, 'Халиуллин М. Р.', '+7 (843) 518-22-40', TRUE),
    (6, 'branch-kzn', 10,
     'Промпарк «Химград»', 'г. Казань, Технополис «Химград», корп. 7', 55.8392, 49.0481, 250, 'Нуриев Р. Ф.', '+7 (843) 224-11-90', TRUE),
    (7, 'branch-kzn', 12,
     'Индустриальный парк «М-7 Лаишево»', 'РТ, Индустриальный парк «М-7 Лаишево»', 55.6211, 49.3812, 400, 'Закиров Т. Н.', '+7 (843) 202-34-15', FALSE);

INSERT INTO customer.client_balances_monthly (branch_id, client_id, period_month, period_year, opening_debt_rub, accrued_rub, paid_rub) VALUES
    ('branch-hq', 1, 11, 2026, 0, 659600, 419600),
    ('branch-hq', 2, 11, 2026, 0, 873600, 873600),
    ('branch-hq', 3, 11, 2026, 69600, 510400, 0),
    ('branch-hq', 6, 11, 2026, 0, 475200, 350000),
    ('branch-kzn', 9, 11, 2026, 0, 595200, 595200),
    ('branch-kzn', 10, 11, 2026, 0, 567600, 372600),
    ('branch-kzn', 12, 11, 2026, 0, 516200, 516200);

-- ----------------------------------------------------------------------------
-- 3. КАТЕГОРИИ, ПОЛНЫЙ ПАРК ТЕХНИКИ (17 ЕД.), ТАРИФЫ И ТЕЛЕМЕТРИЯ (fleet)
-- ----------------------------------------------------------------------------
INSERT INTO fleet.equipment_categories (id, code, name_ru, description) VALUES
    (1, 'excavator', 'Экскаваторы', 'Гусеничные и колёсные экскаваторы 18–35 т'),
    (2, 'crane', 'Автокраны', 'Стреловые автомобильные краны 25–90 т'),
    (3, 'dump_truck', 'Самосвалы', 'Самосвалы 20–32 м³'),
    (4, 'loader', 'Погрузчики', 'Фронтальные и экскаваторы-погрузчики'),
    (5, 'bulldozer', 'Бульдозеры', 'Гусеничные планировщики'),
    (6, 'cherry_picker', 'Автовышки', 'Автогидроподъёмники 18–45 м');

INSERT INTO fleet.equipment (
    id, branch_id, category_id, equipment_type, inventory_number, name, brand, plate_number, vin, year, owner, ownership_type,
    purchase_price, current_value, status, current_site_id, assigned_site, assigned_operator,
    current_hours, month_hours, mileage_km_month, trips_month, hourly_rate, fuel_rate_hour,
    fuel_cost_month, driver_salary_month, repair_cost_month, transport_cost_month, subcontract_cost_month,
    overheads_allocated, revenue_month, downtime_hours_month, next_maintenance_in_hours, specs, notes
) VALUES
    ('eq-1', 'branch-hq', 1, 'excavator', 'EXC-14', 'Komatsu PC210NLC-8', 'Komatsu', 'E 384 CB 777', 'KMTPC210X8849201', 2021, 'ООО «СпецТехЛизинг»', 'leasing',
     15800000, 12400000, 'rented', 1, 'ЖК «Северный квартал» (Москва)', 'Соколов В. П.',
     5420, 194, 0, NULL, 3400, 17.5,
     186000, 106700, 68000, 25000, 38000, 45000, 659600, 24, 80,
     '{"capacity":"22 т","bucketVolume":"1.2 м³","weight":"22 100 кг"}'::jsonb,
     'Зафиксирован рост затрат на ремонт гидроразводки. Простой 24 ч из-за ожидания согласования земляных работ.'),
    ('eq-2', 'branch-hq', 2, 'crane', 'CRN-02', 'Liebherr LTM 1050-3.1 (50т)', 'Liebherr', 'M 719 AO 777', 'W09LTM1050J991204', 2020, 'Собственный парк', 'own',
     32000000, 26500000, 'rented', 2, 'Мостовой переход р. Десна (М-3)', 'Кузнецов А. М.',
     4120, 182, 620, NULL, 4800, 16,
     160000, 127400, 32000, 35000, 0, 60000, 873600, 14, 180,
     '{"capacity":"50 т","boomLength":"38 м + гусёк 16 м","weight":"36 000 кг"}'::jsonb,
     'Высокомаржинальная единица (маржа 52%). Работает по графику 6/1.'),
    ('eq-3', 'branch-hq', 2, 'crane', 'CRN-05', 'Галичанин КС-55713-1 (25т)', 'Галичанин', 'B 552 OP 777', 'XTC557131F0019284', 2022, 'Собственный парк', 'own',
     11500000, 9800000, 'rented', 3, 'Складской комплекс «Внуково-Логистик»', 'Михайлов И. Р.',
     3290, 176, 490, NULL, 2900, 13.5,
     130000, 88000, 18000, 15000, 0, 35000, 510400, 8, 110,
     '{"capacity":"25 т","boomLength":"21.7 м","weight":"21 800 кг"}'::jsonb, NULL),
    ('eq-4', 'branch-hq', 1, 'excavator', 'EXC-04', 'Caterpillar 320D2 GC', 'Caterpillar', 'P 901 MH 199', 'CAT0320DGK9018274', 2019, 'Собственный парк', 'own',
     14200000, 10500000, 'maintenance', NULL, 'Ремонтный бокс (База Дзержинский)', 'Васильев О. С.',
     7890, 92, 0, NULL, 3300, 18.2,
     92000, 50600, 145000, 30000, 0, 40000, 303600, 48, 10,
     '{"capacity":"21.5 т","bucketVolume":"1.1 м³","weight":"21 500 кг"}'::jsonb,
     'В плановом ТО-3: замена фильтров, гидравлических РВД и натяжителей гусениц. Выход на линию в понедельник.'),
    ('eq-5', 'branch-hq', 3, 'dump_truck', 'DMP-04', 'КАМАЗ 6520 (20 м³ / 30т)', 'КАМАЗ', 'K 412 TX 799', 'XTC652030K1849201', 2022, 'ООО «СпецТехЛизинг»', 'leasing',
     9200000, 8100000, 'rented', 4, 'Песчаный карьер «Волоколамский»', 'Григорьев С. М.',
     3840, 198, 4350, 230, 2400, 19.5,
     212000, 99000, 42000, 0, 45000, 32000, 475200, 16, 160,
     '{"capacity":"20 м³ / 30 т","weight":"14 500 кг"}'::jsonb,
     'Выявлен скачок расхода ГСМ (+26.5% к норме). Направлен на калибровку датчика уровня топлива.'),
    ('eq-6', 'branch-hq', 3, 'dump_truck', 'DMP-08', 'Scania P380 CB (20 м³)', 'Scania', 'C 289 OT 777', 'YS2P6X40005829104', 2021, 'Собственный парк', 'own',
     13900000, 11800000, 'rented', NULL, 'Строительство дублёра Кутузовского', 'Попов Д. В.',
     4620, 210, 4410, 252, 2600, 18,
     207000, 105000, 28000, 0, 0, 34000, 546000, 6, 240,
     '{"capacity":"20 м³ / 32 т","weight":"15 200 кг"}'::jsonb, NULL),
    ('eq-7', 'branch-hq', 4, 'loader', 'LDR-01', 'JCB 426ZX (Фронтальный)', 'JCB', 'T 114 EK 197', 'JCB426ZX02194820', 2021, 'Собственный парк', 'own',
     10800000, 9100000, 'rented', NULL, 'Бетонный узел «ЕвроЦемент»', 'Никитин Р. А.',
     3950, 190, 215, NULL, 2700, 14,
     146000, 95000, 22000, 18000, 0, 32000, 513000, 10, 150,
     '{"bucketVolume":"2.1 м³","capacity":"14.5 т","weight":"14 500 кг"}'::jsonb, NULL),
    ('eq-8', 'branch-hq', 5, 'bulldozer', 'BLD-02', 'Shantui SD16 (Бульдозер)', 'Shantui', 'A 604 KH 777', 'SHTSD1600184920', 2022, 'Собственный парк', 'own',
     12200000, 10600000, 'rented', NULL, 'Полигон ТКО «Малинки»', 'Семёнов П. И.',
     3100, 184, 0, NULL, 3100, 19,
     192000, 92000, 34000, 30000, 28000, 38000, 570400, 12, 90,
     '{"capacity":"17.5 т","bucketVolume":"Отвал прямой 4.5 м³","weight":"17 500 кг"}'::jsonb, NULL),
    ('eq-9', 'branch-hq', 2, 'crane', 'CRN-09', 'Ивановец КС-45717-1Р (25т)', 'Ивановец', 'H 337 BA 777', 'XTC457171E0028471', 2020, 'Собственный парк', 'own',
     9800000, 7900000, 'available', NULL, 'Центральная база «Южная»', NULL,
     4980, 64, 185, NULL, 2800, 13,
     45000, 32000, 15000, 0, 0, 25000, 179200, 52, 210,
     '{"capacity":"25 т","boomLength":"30.7 м","weight":"23 400 кг"}'::jsonb,
     'Свободен к аренде. Находится на консервации между сменами. Готов к немедленной подаче на объект.'),
    ('eq-10', 'branch-hq', 6, 'cherry_picker', 'CHP-01', 'Tadano AT-220 (Автовышка 22м)', 'Tadano', 'O 812 PK 777', 'TDNAT22099182741', 2021, 'Собственный парк', 'own',
     8400000, 7200000, 'rented', NULL, 'Монтаж фасадов ТРЦ «Саларис»', 'Крылов Е. В.',
     2890, 168, 440, NULL, 2500, 11,
     101000, 84000, 12000, 0, 0, 28000, 420000, 8, 190,
     '{"capacity":"250 кг люлька","boomLength":"22 м","weight":"8 500 кг"}'::jsonb, NULL),
    ('eq-11', 'branch-hq', 1, 'excavator', 'EXC-19', 'Hyundai R220LC-9S', 'Hyundai', 'X 602 PP 777', 'HYR220LC90192834', 2022, 'ООО «СпецТехЛизинг»', 'leasing',
     14900000, 12900000, 'reserve', NULL, 'Центральная база «Южная»', NULL,
     2420, 36, 0, NULL, 3300, 17,
     33000, 18000, 8000, 0, 0, 22000, 118800, 68, 260,
     '{"capacity":"21.9 т","bucketVolume":"1.1 м³","weight":"21 900 кг"}'::jsonb,
     'Резервная машина под контракт с МосАвтодором. Планируемый старт с 15 числа.'),
    ('eq-12', 'branch-hq', 3, 'dump_truck', 'DMP-12', 'Shacman X3000 (8x4 / 26 м³)', 'Shacman', 'P 115 CT 799', 'SX4255NV32488190', 2023, 'Собственный парк', 'own',
     11200000, 10400000, 'rented', NULL, 'Строительство дублёра МКАД', 'Федотов Н. А.',
     1950, 215, 4950, 268, 2600, 20,
     236000, 107500, 19000, 0, 36000, 34000, 559000, 10, 140,
     '{"capacity":"26 м³ / 35 т","weight":"16 800 кг"}'::jsonb, NULL),
    ('eq-kzn-1', 'branch-kzn', 1, 'excavator', 'KZN-EXC-01', 'Volvo EC220DL (Гусеничный)', 'Volvo', '16 TA 4012', 'VCEC220DL00219401', 2022, 'Собственный парк (Филиал Казань)', 'own',
     16200000, 13800000, 'rented', 5, 'Трасса М-12 (обход Казани, км 74)', 'Сафиуллин Р. Ф.',
     3680, 186, 0, NULL, 3200, 16.5,
     199400, 102300, 24000, 22000, 34000, 36000, 595200, 8, 130,
     '{"capacity":"22.5 т","bucketVolume":"1.2 м³","weight":"22 500 кг"}'::jsonb,
     'Закреплён за долгосрочным объектом ООО «ТатСтройМост».'),
    ('eq-kzn-2', 'branch-kzn', 2, 'crane', 'KZN-CRN-01', 'XCMG QY30K5-I (Автокран 30т)', 'XCMG', 'K 821 BT 116', 'LXGCPA301N0018412', 2023, 'Собственный парк (Филиал Казань)', 'own',
     14800000, 13100000, 'rented', 6, 'Промпарк «Химград» (Казань)', 'Галеев Д. Ш.',
     2410, 172, 580, NULL, 3300, 14,
     156500, 94600, 16000, 0, 0, 32000, 567600, 6, 38,
     '{"capacity":"30 т","boomLength":"40.5 м + гусёк 8.3 м","weight":"32 600 кг"}'::jsonb,
     'Приближение планового ТО-2 (осталось 38 м/ч).'),
    ('eq-kzn-3', 'branch-kzn', 3, 'dump_truck', 'KZN-DMP-01', 'КАМАЗ 6520-6012 Люкс (20 м³)', 'КАМАЗ', 'E 509 PK 716', 'XTC652060N1920411', 2023, 'ООО «СпецТехЛизинг»', 'leasing',
     9800000, 8900000, 'rented', NULL, 'Карьер «Сокуры» → ИТ-парк Иннополис', 'Мухаметшин А. Н.',
     2920, 204, 4896, 204, 2300, 19,
     282000, 102000, 21000, 0, 29000, 29000, 469200, 12, 185,
     '{"capacity":"20 м³ / 28 т","weight":"14 400 кг"}'::jsonb,
     'Зафиксирован повышенный расход ГСМ на плече 24 км — выставлен Alert к отчёту в конце месяца.'),
    ('eq-kzn-4', 'branch-kzn', 4, 'loader', 'KZN-LDR-01', 'SDLG LG956L (Фронтальный 3 м³)', 'SDLG', '16 TC 8840', 'SDLG956L00491822', 2022, 'Собственный парк (Филиал Казань)', 'own',
     8900000, 7400000, 'available', NULL, 'База Филиала «Поволжье» (ул. Техническая, 52)', 'Закиров Т. М.',
     3140, 112, 190, NULL, 2600, 14.5,
     105500, 56000, 14000, 12000, 0, 24000, 291200, 20, 195,
     '{"capacity":"5 т / ковш 3.0 м³","bucketVolume":"3.0 м³","weight":"17 100 кг"}'::jsonb,
     'Свободен, готов к подаче постоянным заказчикам в Казани и Иннополисе.'),
    ('eq-kzn-5', 'branch-kzn', 5, 'bulldozer', 'KZN-BLD-01', 'ЧТЗ Б10М.0111-1Е (Бульдозер)', 'ЧТЗ', '16 TE 3091', 'CHTZB10M99104218', 2021, 'Собственный парк (Филиал Казань)', 'own',
     10400000, 8200000, 'rented', 7, 'Индустриальный парк «М-7 Лаишево»', 'Хасанов Р. И.',
     4250, 178, 0, NULL, 2900, 18.5,
     214000, 89000, 28000, 24000, 0, 31000, 516200, 10, 120,
     '{"capacity":"19.5 т","bucketVolume":"Отвал полусферический 4.75 м³","weight":"19 500 кг"}'::jsonb, NULL);

INSERT INTO fleet.equipment_tariffs (equipment_id, valid_from, hourly_rate_rub, shift_rate_rub, fuel_norm_l_hour, is_active) VALUES
    ('eq-1', '2026-01-01', 3400, 27200, 17.5, TRUE),
    ('eq-2', '2026-01-01', 4800, 38400, 16, TRUE),
    ('eq-3', '2026-01-01', 2900, 23200, 13.5, TRUE),
    ('eq-5', '2026-01-01', 2400, 19200, 19.5, TRUE),
    ('eq-kzn-1', '2026-01-01', 3200, 25600, 16.5, TRUE),
    ('eq-kzn-2', '2026-01-01', 3300, 26400, 14, TRUE),
    ('eq-kzn-3', '2026-01-01', 2300, 18400, 19, TRUE);

INSERT INTO fleet.equipment_telemetry_bindings (equipment_id, tracker_imei, dut_enabled, can_enabled, status, last_packet_at) VALUES
    ('eq-1', '864290041120911', TRUE, TRUE, 'online', '2026-11-02T18:10:00Z'),
    ('eq-2', '864290041120922', TRUE, TRUE, 'online', '2026-11-02T18:10:00Z'),
    ('eq-3', '864290041120933', TRUE, FALSE, 'online', '2026-11-02T18:08:00Z'),
    ('eq-5', '864290041120955', TRUE, TRUE, 'online', '2026-11-02T18:11:00Z'),
    ('eq-kzn-1', '864290041120961', TRUE, TRUE, 'online', '2026-11-02T18:05:00Z'),
    ('eq-kzn-2', '864290041120962', TRUE, TRUE, 'online', '2026-11-02T18:09:00Z'),
    ('eq-kzn-3', '864290041120963', TRUE, TRUE, 'online', '2026-11-02T18:12:00Z');

INSERT INTO fleet.equipment_telemetry_daily (
    branch_id, equipment_id, doc_date, can_engine_hours, gps_mileage_km,
    dut_fuel_consumed_l, dut_fuel_drained_l, idle_engine_minutes, geofence_violations
) VALUES
    ('branch-hq', 'eq-1', '2026-11-02', 10.2, 0, 182, 0, 25, 0),
    ('branch-hq', 'eq-2', '2026-11-02', 10, 34, 160, 0, 40, 0),
    ('branch-hq', 'eq-5', '2026-11-02', 12, 264, 295, 15, 55, 0),
    ('branch-kzn', 'eq-kzn-1', '2026-11-02', 10, 0, 165, 0, 15, 0),
    ('branch-kzn', 'eq-kzn-3', '2026-11-02', 12, 288, 282, 12, 35, 0);

-- ----------------------------------------------------------------------------
-- 4. ТО И РЕМОНТЫ (maintenance)
-- ----------------------------------------------------------------------------
INSERT INTO maintenance.service_schedules (branch_id, equipment_id, interval_hours, last_service_hours, next_service_hours, warning_threshold_hours) VALUES
    ('branch-hq', 'eq-1', 250, 5250, 5500, 25),
    ('branch-hq', 'eq-4', 250, 7650, 7900, 25),
    ('branch-kzn', 'eq-kzn-2', 250, 2198, 2448, 40);

INSERT INTO maintenance.maintenance_logs (
    id, branch_id, equipment_id, doc_date, maintenance_type, engine_hours_at_service,
    description, parts_cost, labor_cost, service_contractor, downtime_hours
) VALUES
    (1, 'branch-hq', 'eq-4', '2026-11-01', 'scheduled_to', 7890,
     'Плановое ТО-3: замена фильтров ДВС, гидролиний РВД и натяжителей гусениц', 98000, 47000, 'Собственная ремзона (Дзержинский)', 48),
    (2, 'branch-hq', 'eq-1', '2026-10-28', 'breakdown_repair', 5360,
     'Замена рукава высокого давления на стреле и уплотнений гидроцилиндра', 46000, 22000, 'ООО «ГидроСервис-МСК»', 12);

INSERT INTO maintenance.spare_parts_usage (branch_id, maintenance_log_id, equipment_id, doc_date, part_name, part_sku, quantity, total_cost_rub) VALUES
    ('branch-hq', 1, 'eq-4', '2026-11-01', 'Комплект фильтров ТО-3 CAT C7.1 + HVLP 46', 'CAT-320D-KIT3', 1, 64000),
    ('branch-hq', 2, 'eq-1', '2026-10-28', 'Рукав РВД 2SN DN16 + фитинги JIC', 'KMT-RVD-210', 2, 28500);

-- ----------------------------------------------------------------------------
-- 5. ВОДИТЕЛИ, ЗАКРЕПЛЕНИЯ, КАРТЫ, ТАБЕЛЬ И НАЧИСЛЕНИЯ (driver — 18 чел.)
-- ----------------------------------------------------------------------------
INSERT INTO driver.drivers (id, branch_id, name, phone, max_linked, shift_roster) VALUES
    ('drv-1', 'branch-hq', 'Соколов В. П.', '+7 (916) 510-22-01', TRUE, 'shift_1'),
    ('drv-1b', 'branch-hq', 'Тимофеев А. Г.', '+7 (916) 510-22-02', TRUE, 'shift_2'),
    ('drv-2', 'branch-hq', 'Кузнецов А. М.', '+7 (926) 441-18-09', TRUE, 'shift_1'),
    ('drv-2b', 'branch-hq', 'Белов К. Н.', '+7 (926) 441-18-10', TRUE, 'shift_2'),
    ('drv-3', 'branch-hq', 'Михайлов И. Р.', '+7 (903) 782-90-14', TRUE, 'shift_1'),
    ('drv-4', 'branch-hq', 'Васильев О. С.', '+7 (915) 602-31-45', TRUE, 'shift_1'),
    ('drv-5', 'branch-hq', 'Григорьев С. М.', '+7 (925) 319-77-20', TRUE, 'shift_1'),
    ('drv-6', 'branch-hq', 'Попов Д. В.', '+7 (916) 890-12-33', TRUE, 'shift_1'),
    ('drv-7', 'branch-hq', 'Никитин Р. А.', '+7 (909) 244-56-81', TRUE, 'shift_1'),
    ('drv-8', 'branch-hq', 'Семёнов П. И.', '+7 (910) 533-40-19', TRUE, 'shift_1'),
    ('drv-9', 'branch-hq', 'Крылов Е. В.', '+7 (905) 611-28-94', TRUE, 'shift_1'),
    ('drv-10', 'branch-hq', 'Федотов Н. А.', '+7 (929) 704-15-62', TRUE, 'shift_1'),
    ('drv-kzn-1', 'branch-kzn', 'Сафиуллин Р. Ф.', '+7 (917) 250-44-01', TRUE, 'shift_1'),
    ('drv-kzn-1b', 'branch-kzn', 'Нуруллин И. М.', '+7 (917) 250-44-02', TRUE, 'shift_2'),
    ('drv-kzn-2', 'branch-kzn', 'Галеев Д. Ш.', '+7 (987) 412-88-15', TRUE, 'shift_1'),
    ('drv-kzn-3', 'branch-kzn', 'Мухаметшин А. Н.', '+7 (927) 609-33-70', TRUE, 'shift_1'),
    ('drv-kzn-4', 'branch-kzn', 'Закиров Т. М.', '+7 (917) 831-19-04', TRUE, 'shift_1'),
    ('drv-kzn-5', 'branch-kzn', 'Хасанов Р. И.', '+7 (937) 522-71-29', TRUE, 'shift_1');

INSERT INTO driver.driver_equipment_bindings (branch_id, driver_id, equipment_id, is_temporary_replacement) VALUES
    ('branch-hq', 'drv-1', 'eq-1', FALSE),
    ('branch-hq', 'drv-1b', 'eq-1', FALSE),
    ('branch-hq', 'drv-2', 'eq-2', FALSE),
    ('branch-hq', 'drv-2b', 'eq-2', FALSE),
    ('branch-hq', 'drv-3', 'eq-3', FALSE),
    ('branch-hq', 'drv-3', 'eq-9', FALSE),
    ('branch-hq', 'drv-4', 'eq-4', FALSE),
    ('branch-hq', 'drv-4', 'eq-11', FALSE),
    ('branch-hq', 'drv-5', 'eq-5', FALSE),
    ('branch-hq', 'drv-6', 'eq-6', FALSE),
    ('branch-hq', 'drv-7', 'eq-7', FALSE),
    ('branch-hq', 'drv-8', 'eq-8', FALSE),
    ('branch-hq', 'drv-9', 'eq-10', FALSE),
    ('branch-hq', 'drv-10', 'eq-12', FALSE),
    ('branch-kzn', 'drv-kzn-1', 'eq-kzn-1', FALSE),
    ('branch-kzn', 'drv-kzn-1b', 'eq-kzn-1', FALSE),
    ('branch-kzn', 'drv-kzn-2', 'eq-kzn-2', FALSE),
    ('branch-kzn', 'drv-kzn-3', 'eq-kzn-3', FALSE),
    ('branch-kzn', 'drv-kzn-4', 'eq-kzn-4', FALSE),
    ('branch-kzn', 'drv-kzn-5', 'eq-kzn-5', FALSE);

INSERT INTO driver.driver_cards (id, branch_id, driver_id, card_last4, monthly_limit_rub, is_active) VALUES
    (1, 'branch-hq', 'drv-1', '4819', 150000, TRUE),
    (2, 'branch-hq', 'drv-1b', '4820', 150000, TRUE),
    (3, 'branch-hq', 'drv-2', '1809', 150000, TRUE),
    (4, 'branch-hq', 'drv-2b', '1810', 150000, TRUE),
    (5, 'branch-hq', 'drv-3', '9014', 150000, TRUE),
    (6, 'branch-hq', 'drv-4', '3145', 150000, TRUE),
    (7, 'branch-hq', 'drv-5', '7720', 180000, TRUE),
    (8, 'branch-hq', 'drv-6', '1233', 180000, TRUE),
    (9, 'branch-hq', 'drv-7', '5681', 150000, TRUE),
    (10, 'branch-hq', 'drv-8', '4019', 150000, TRUE),
    (11, 'branch-hq', 'drv-9', '2894', 120000, TRUE),
    (12, 'branch-hq', 'drv-10', '1562', 150000, TRUE),
    (13, 'branch-kzn', 'drv-kzn-1', '4401', 150000, TRUE),
    (14, 'branch-kzn', 'drv-kzn-1b', '4402', 150000, TRUE),
    (15, 'branch-kzn', 'drv-kzn-2', '8815', 150000, TRUE),
    (16, 'branch-kzn', 'drv-kzn-3', '3370', 180000, TRUE),
    (17, 'branch-kzn', 'drv-kzn-4', '1904', 150000, TRUE),
    (18, 'branch-kzn', 'drv-kzn-5', '7129', 150000, TRUE);

INSERT INTO driver.driver_timesheet_days (branch_id, driver_id, doc_date, day_code, worked_hours) VALUES
    ('branch-hq', 'drv-1', '2026-11-01', 'Я', 10),
    ('branch-hq', 'drv-1', '2026-11-02', 'Я', 14),
    ('branch-hq', 'drv-2', '2026-11-02', 'Я', 10),
    ('branch-hq', 'drv-3', '2026-11-02', 'Я', 10),
    ('branch-hq', 'drv-5', '2026-11-02', 'Я', 12),
    ('branch-hq', 'drv-6', '2026-11-01', 'Я', 10),
    ('branch-hq', 'drv-7', '2026-11-01', 'Я', 10),
    ('branch-kzn', 'drv-kzn-1', '2026-11-02', 'Я', 10),
    ('branch-kzn', 'drv-kzn-2', '2026-11-01', 'Я', 10),
    ('branch-kzn', 'drv-kzn-3', '2026-11-02', 'Я', 12);

INSERT INTO driver.driver_payroll_monthly (
    branch_id, driver_id, period_month, period_year, total_hours,
    accrued_salary_rub, card_balance_rub, fuel_discrepancy_rub, reconciled
) VALUES
    ('branch-hq', 'drv-1', 11, 2026, 194, 106700, 18200, 0, FALSE),
    ('branch-hq', 'drv-2', 11, 2026, 182, 127400, 16000, 0, TRUE),
    ('branch-hq', 'drv-5', 11, 2026, 198, 99000, 20150, 4940, FALSE),
    ('branch-kzn', 'drv-kzn-1', 11, 2026, 186, 102300, 10725, 0, TRUE),
    ('branch-kzn', 'drv-kzn-3', 11, 2026, 204, 102000, 19110, 4290, FALSE);

-- ----------------------------------------------------------------------------
-- 6. СУБАРЕНДА / ПРИВЛЕЧЁННАЯ ТЕХНИКА ЧАСТНИКОВ (subrent)
-- ----------------------------------------------------------------------------
INSERT INTO subrent.private_contractors (id, branch_id, name, legal_form, inn, phone, bank_requisites) VALUES
    (1, 'branch-hq', 'ИП Громов Дмитрий Алексеевич (Частник)', 'ip', '772400112233', '+7 (916) 711-20-30',
     'ОГРНИП 321774600099112 · Р/с 40802810500000088112 в АО «Столичный Банк»'),
    (2, 'branch-kzn', 'Хайруллин А. В. (Самозанятый НПД)', 'self_employed', '165800991122', '+7 (917) 390-55-12',
     'Карта СБП +7 (917) 390-55-12 · Чек ФЗ № 422-ФЗ «Мой налог»');

INSERT INTO subrent.subrent_contracts (id, branch_id, contractor_id, accounting_subject, contract_number, doc_date, hourly_cost_rub) VALUES
    (1, 'branch-hq', 1, 'ooo_specialtech', 'ДОГ-СУБ-МСК-2026/004', '2026-07-02', 2200),
    (2, 'branch-kzn', 2, 'ooo_specialtech', 'ДОГ-СУБ-КЗН-2026/002', '2026-09-10', 1950);

INSERT INTO subrent.subrent_equipment (branch_id, contractor_id, equipment_id, purchase_hourly_rate_rub, target_margin_delta_rub) VALUES
    ('branch-hq', 1, 'eq-1', 2200, 1200),
    ('branch-kzn', 2, 'eq-kzn-1', 1950, 1250);

INSERT INTO subrent.subrent_shifts (branch_id, subrent_contract_id, equipment_id, doc_date, worked_hours, subcontract_cost_rub) VALUES
    ('branch-hq', 1, 'eq-1', '2026-11-02', 10, 22000),
    ('branch-kzn', 2, 'eq-kzn-1', '2026-11-02', 10, 19500);

INSERT INTO subrent.subrent_settlements (branch_id, contractor_id, subrent_contract_id, period_month, period_year, accrued_rub, paid_rub) VALUES
    ('branch-hq', 1, 1, 11, 2026, 38000, 20000),
    ('branch-kzn', 2, 2, 11, 2026, 34000, 34000);

-- ----------------------------------------------------------------------------
-- 7. КОНТУР CRM: 11 СДЕЛОК, ЧАТ, ПОДТВЕРЖДЕНИЯ И БОТ MAX (crm)
-- ----------------------------------------------------------------------------
INSERT INTO crm.deals (
    id, branch_id, client_id, client_name, contact_person, phone, client_type, has_contract,
    accounting_subject, equipment_type, equipment_assigned_id, assigned_driver_id,
    assigned_driver_name, assigned_driver_phone, driver_assignment_mode,
    hours_requested, shifts_requested, hourly_rate_agreed, estimated_amount,
    stage, debt_amount, paid_amount, site_address, doc_date, manager
) VALUES
    ('deal-1', 'branch-hq', 1, 'ООО «Монолит-Строй»', 'Захаров Роман Олегович', '+7 (495) 781-44-12',
     'legal_entity', TRUE, 'ooo_specialtech', 'excavator', 'eq-1', 'drv-1', 'Соколов В. П.', '+7 (916) 510-22-01', 'timesheet_shift',
     240, 30, 3400, 816000, 'active', 240000, 419600, 'Москва, Дмитровское шоссе, вл. 82', '2026-10-14', 'Елисеев Д. М.'),
    ('deal-2', 'branch-hq', 2, 'АО «Автодор-Инвест»', 'Степанов Илья Борисович', '+7 (495) 912-30-00',
     'legal_entity', TRUE, 'ooo_specialtech', 'crane', 'eq-2', 'drv-2', 'Кузнецов А. М.', '+7 (926) 441-18-09', 'timesheet_shift',
     300, 38, 4800, 1440000, 'active', 0, 873600, 'Калужская область, мостовой переход р. Десна', '2026-10-18', 'Орлов П. С.'),
    ('deal-3', 'branch-hq', 3, 'ООО «ГрандСтройИнвест»', 'Карпов Геннадий Сергеевич', '+7 (916) 334-11-88',
     'legal_entity', TRUE, 'ooo_specialtech', 'crane', 'eq-3', 'drv-3', 'Михайлов И. Р.', '+7 (903) 782-90-14', 'default_single',
     160, 20, 2900, 464000, 'active', 580000, 0, 'Москва, пос. Московский, ТРЦ «Плаза»', '2026-10-22', 'Елисеев Д. М.'),
    ('deal-4', 'branch-hq', 4, 'ООО «ДорСтройХолдинг»', 'Воронов Андрей Викторович', '+7 (926) 450-20-10',
     'legal_entity', TRUE, 'ooo_specialtech', 'dump_truck', NULL, NULL, NULL, NULL, NULL,
     350, 44, 2500, 875000, 'contract', 0, 0, 'М-12 «Восток», 44-й км', '2026-10-28', 'Орлов П. С.'),
    ('deal-5', 'branch-hq', 5, 'ГК «Пионер Развитие»', 'Беляева Марина Игоревна', '+7 (495) 604-89-11',
     'legal_entity', TRUE, 'ooo_specialtech', 'loader', NULL, NULL, NULL, NULL, NULL,
     120, 15, 2700, 324000, 'calculation', 0, 0, 'Москва, ул. Полярная, д. 25', '2026-11-01', 'Елисеев Д. М.'),
    ('deal-6', 'branch-hq', 7, 'ООО «ТрансСтройСеть»', 'Алексеев Денис Константинович', '+7 (903) 712-40-55',
     'legal_entity', TRUE, 'ooo_specialtech', 'excavator', NULL, NULL, NULL, NULL, NULL,
     200, 25, 3300, 660000, 'lead', 0, 0, 'МО, г. Химки, промзона Северная', '2026-11-02', 'Орлов П. С.'),
    ('deal-7', 'branch-hq', 8, 'ООО «ИнфраИнжиниринг»', 'Марков Юрий Павлович', '+7 (495) 332-90-88',
     'legal_entity', TRUE, 'ooo_specialtech', 'crane', NULL, NULL, NULL, NULL, NULL,
     80, 10, 4800, 384000, 'lead', 0, 0, 'Москва, Котельники, логистический парк', '2026-11-03', 'Елисеев Д. М.'),
    ('deal-kzn-1', 'branch-kzn', 9, 'ООО «ТатСтройМост»', 'Халиуллин Марат Рашидович', '+7 (843) 518-22-40',
     'legal_entity', TRUE, 'ooo_specialtech', 'excavator', 'eq-kzn-1', 'drv-kzn-1', 'Сафиуллин Р. Ф.', '+7 (917) 250-44-01', 'timesheet_shift',
     200, 25, 3200, 640000, 'active', 0, 595200, 'г. Казань, трасса М-12, км 74', '2026-10-16', 'Волков И. А.'),
    ('deal-kzn-2', 'branch-kzn', 10, 'АО «КазаньПромИнвест»', 'Нуриев Рустем Фаритович', '+7 (843) 224-11-90',
     'legal_entity', TRUE, 'ooo_specialtech', 'crane', 'eq-kzn-2', 'drv-kzn-2', 'Галеев Д. Ш.', '+7 (987) 412-88-15', 'default_single',
     180, 23, 3300, 594000, 'active', 195000, 372600, 'г. Казань, Технополис «Химград», корп. 7', '2026-10-20', 'Волков И. А.'),
    ('deal-kzn-3', 'branch-kzn', 11, 'ООО «ВолгаДорСервис»', 'Егоров Сергей Анатольевич', '+7 (917) 881-44-09',
     'legal_entity', TRUE, 'ooo_specialtech', 'loader', NULL, NULL, NULL, NULL, NULL,
     140, 18, 2600, 364000, 'contract', 0, 0, 'РТ, г. Иннополис, ул. Университетская, 12', '2026-11-01', 'Волков И. А.'),
    ('deal-kzn-4', 'branch-kzn', 13, 'Ахметов И. Р. (Частный заказ)', 'Ахметов Ильдар', '+7 (987) 210-77-31',
     'individual', FALSE, 'ip_specialtechnica', 'loader', NULL, NULL, NULL, NULL, NULL,
     24, 3, 2600, 62400, 'lead', 0, 0, 'Казань, пос. Салмачи, ул. Центральная, уч. 18', '2026-11-03', 'Волков И. А.');

INSERT INTO crm.deal_shift_logs (id, deal_id, branch_id, doc_date, shift_slot, hours) VALUES
    ('dlog-1', 'deal-1', 'branch-hq', '2026-11-01', 1, 10),
    ('dlog-2', 'deal-kzn-1', 'branch-kzn', '2026-11-02', 1, 10);

INSERT INTO crm.deal_stage_history (deal_id, from_stage, to_stage, changed_by) VALUES
    ('deal-1', 'contract', 'active', 'Орлов П. С.'),
    ('deal-kzn-1', 'contract', 'active', 'Волков И. А.');

INSERT INTO crm.client_communications (id, branch_id, deal_id, doc_date, sender_name, sender_role, message_text, attachment) VALUES
    ('msg-1', 'branch-hq', 'deal-1', '2026-11-02', 'Захаров Р. О. (ООО «Монолит-Строй»)', 'client',
     'Добрый день! Направляем карточку реквизитов для выставления счёта в ООО «SpecialTech» и фото заезда на площадку Дмитровское ш., 82.',
     '{"id":"att-1","name":"Реквизиты_ООО_Монолит_Строй.pdf","size":245760,"mimeType":"application/pdf","category":"requisites"}'::jsonb),
    ('msg-2', 'branch-hq', 'deal-1', '2026-11-02', 'Соколов В. П. (Машинист Komatsu PC210)', 'driver',
     'На объекте ЖК «Северный квартал» отработал смену, сделал фото площадки и счётчика моточасов на конец смены.',
     '{"id":"att-2","name":"Фото_объекта_Северный_квартал.jpg","size":1482000,"mimeType":"image/jpeg","category":"site_photo"}'::jsonb),
    ('msg-3', 'branch-hq', NULL, '2026-11-02', 'Орлов П. С. (Fleet Manager)', 'fleet_manager',
     'Принято. Ждём разрешение администратора на закрытие смены SH-MSK-409 и подтверждение часов.', NULL),
    ('msg-kzn-1', 'branch-kzn', 'deal-kzn-1', '2026-11-02', 'Халиуллин М. Р. (ООО «ТатСтройМост»)', 'client',
     'Отправили обновлённые реквизиты и фото подъездных путей на М-12 км 74. Самосвалы выполнили 14 рейсов.',
     '{"id":"att-kzn-1","name":"Карточка_предприятия_ТатСтройМост.docx","size":184320,"mimeType":"application/vnd.openxmlformats-officedocument.wordprocessingml.document","category":"requisites"}'::jsonb),
    ('msg-kzn-2', 'branch-kzn', NULL, '2026-11-02', 'Волков И. А. (Fleet Manager)', 'fleet_manager',
     'Подтверждение рейсов и закрытие смены SH-KZN-102 активируется после согласования администратором.', NULL);

INSERT INTO crm.deal_confirmations (branch_id, deal_id, doc_date, confirmation_type, label, value_text, approved_by_admin) VALUES
    ('branch-hq', 'deal-1', '2026-11-02', 'hours', 'Подтверждение прораба по смене SH-MSK-409', '10 ч (спор по 4 ч)', FALSE),
    ('branch-kzn', 'deal-kzn-1', '2026-11-02', 'shift_close', 'Подтверждение смены М-12 км 74', '10 ч (утверждено)', TRUE);

INSERT INTO crm.max_customer_bot_configs (
    branch_id, enabled, allow_new_rental_requests, allow_shift_hour_confirmation,
    allow_site_chat_and_photos, auto_route_to_1c, require_manager_moderation
) VALUES
    ('branch-hq', TRUE, TRUE, TRUE, TRUE, TRUE, FALSE),
    ('branch-kzn', TRUE, TRUE, TRUE, TRUE, TRUE, FALSE);

-- ----------------------------------------------------------------------------
-- 8. СУБЪЕКТЫ 1С, ДОГОВОРЫ (10), СПОРЫ, ИСТОРИЯ (4), ЗАКАЗЫ (7), P&L (erp)
-- ----------------------------------------------------------------------------
INSERT INTO erp.accounting_subjects (
    id, entity_name, short_name, tax_system, inn, odata_url, api_login, exchange_format,
    auto_sync_docs, enabled, connection_status, routing_rules, last_checked_at
) VALUES
    ('ooo_specialtech', 'ООО «SpecialTech»', 'ООО SpecialTech', 'ОСНО (с НДС 20%)', '7700912345',
     'https://1c.specialtech.local/ooo_base/odata/standard.odata', 'odata_ooo_sync', 'odata_v3', TRUE, TRUE, 'connected',
     '{"legalEntityTarget":"ooo_specialtech","individualWithContractTarget":"ip_specialtechnica","individualWithoutContractTarget":"ip_specialtechnica","allowIndividualWithoutContract":true,"requireContractForLegalEntity":true}'::jsonb,
     '2026-11-02T09:00:00Z'),
    ('ip_specialtechnica', 'ИП «SpecialTechnica»', 'ИП SpecialTechnica', 'УСН 6% (Без НДС)', '502700889911',
     'https://1c.specialtech.local/ip_base/odata/standard.odata', 'odata_ip_sync', 'odata_v3', TRUE, TRUE, 'connected',
     '{"legalEntityTarget":"ooo_specialtech","individualWithContractTarget":"ip_specialtechnica","individualWithoutContractTarget":"ip_specialtechnica","allowIndividualWithoutContract":true,"requireContractForLegalEntity":true}'::jsonb,
     '2026-11-02T09:00:00Z');

INSERT INTO erp.contracts (
    id, branch_id, client_id, number, title, kind, counterparty, accounting_subject,
    status, doc_date, author_name, amount_rub, dispute_amount_rub, dispute_reason,
    linked_order_number, in_knowledge_base, content
) VALUES
    ('leg-1', 'branch-hq', 1, 'ДОГ-МСК-2026/014',
     'Договор аренды спецтехники с экипажем № ДОГ-МСК-2026/014 (ООО «Монолит-Строй»)', 'contract',
     'ООО «Монолит-Строй»', 'ooo_specialtech', 'active', '2026-06-05', 'Воронова Е. В. (Юрист)',
     1850000, NULL, NULL, 'RO-MSK-2026-101', TRUE,
     $doc$ДОГОВОР АРЕНДЫ СТРОИТЕЛЬНОЙ СПЕЦТЕХНИКИ С ЭКИПАЖЕМ № ДОГ-МСК-2026/014

г. Москва                                                                  «05» июня 2026 г.

Общество с ограниченной ответственностью «SpecialTech» (ООО «SpecialTech»), именуемое в дальнейшем «Арендодатель», в лице Генерального директора Игнатова Виктора Петровича (вымышленное лицо), действующего на основании Устава, с одной стороны, и
Общество с ограниченной ответственностью «Монолит-Строй» (ООО «Монолит-Строй»), именуемое в дальнейшем «Арендатор», в лице Генерального директора Захарова Романа Олеговича (вымышленное лицо), действующего на основании Устава, с другой стороны, заключили настоящий Договор о предоставлении строительной спецтехники с экипажем (Komatsu PC210NLC-8, инв. EXC-14) на объект ЖК «Северный квартал» по ставке 3 400 ₽/м-ч в т.ч. НДС 20% в соответствии со ст. 632–641 ГК РФ.$doc$),

    ('leg-2', 'branch-kzn', 9, 'ДОГ-КЗН-2026/009',
     'Договор оказания услуг спецтехникой на М-12 № ДОГ-КЗН-2026/009 (ООО «ТатСтройМост»)', 'contract',
     'ООО «ТатСтройМост»', 'ooo_specialtech', 'active', '2026-06-18', 'Воронова Е. В. (Юрист)',
     2420000, NULL, NULL, 'RO-KZN-2026-201', TRUE,
     $doc$ДОГОВОР АРЕНДЫ СПЕЦТЕХНИКИ С ЭКИПАЖЕМ (И ОКАЗАНИЯ УСЛУГ МЕХАНИЗМАМИ) № ДОГ-КЗН-2026/009

г. Казань                                                                  «18» июня 2026 г.

ООО «SpecialTech» (филиал «Поволжье», ПОДР-КЗН-02) и ООО «ТатСтройМост» (директор Халиуллин М. Р.) заключили настоящий Договор на оказание услуг спецтехникой на участке трассы М-12 (км 74, РТ). Учёт часов по ЭСМ-7 и путевым листам ПЛ-КЗН-, предельная цена 2 420 000 ₽ в т.ч. НДС 20%. Подсудность — Арбитражный суд Республики Татарстан.$doc$),

    ('leg-3', 'branch-hq', 1, 'ДС-МСК-2026/014-1',
     'Дополнительное соглашение № 1 к Договору № ДОГ-МСК-2026/014 (продление и тариф перегона)', 'addendum',
     'ООО «Монолит-Строй»', 'ooo_specialtech', 'review', '2026-07-14', 'Воронова Е. В. (Юрист)',
     420000, NULL, NULL, 'RO-MSK-2026-101', FALSE,
     $doc$ДОПОЛНИТЕЛЬНОЕ СОГЛАШЕНИЕ № 1 к Договору № ДОГ-МСК-2026/014 от «05» июня 2026 г.
Продление работы Komatsu PC210NLC-8 (EXC-14) на 120 м/ч (420 000 ₽ в т.ч. НДС 20%). При совпадении начала смены (08:00) с началом работ на объекте время перегона равно 0 ч; самостоятельный перегон между удалёнными объектами — 2 500 ₽/ч.$doc$),

    ('leg-4', 'branch-hq', 3, 'СПР-МСК-2026/003',
     'Досудебная претензия по простою 24 м/ч Komatsu PC210 (ООО «ГрандСтройИнвест»)', 'dispute',
     'ООО «ГрандСтройИнвест»', 'ooo_specialtech', 'dispute', '2026-07-10', 'Воронова Е. В. (Юрист)',
     680000, 81600, 'Отказ прораба подписывать 24 ч простоя при отсутствии ордера ОАТИ; приложены треки ГЛОНАСС и рапорт ЭСМ-7.',
     'RO-MSK-2026-103', TRUE,
     $doc$ДОСУДЕБНАЯ ПРЕТЕНЗИЯ № СПР-МСК-2026/003 (ч. 5 ст. 4 АПК РФ)
Кому: ООО «ГрандСтройИнвест». Требование об оплате технологического простоя за период 06.07.2026–08.07.2026 (24 м/ч × 3 400 ₽ = 81 600 ₽) по ст. 614, п. 2 ст. 781 ГК РФ, подтверждено данными ГЛОНАСС и рапортами ЭСМ-7.$doc$),

    ('leg-5', 'branch-kzn', 10, 'СПР-КЗН-2026/002',
     'Претензия по просрочке оплаты КС-2 / УПД (> 14 дней, АО «КазаньПромИнвест»)', 'claim',
     'АО «КазаньПромИнвест»', 'ooo_specialtech', 'dispute', '2026-07-15', 'Воронова Е. В. (Юрист)',
     540000, 185000, 'Просрочка оплаты по подписанным актам КС2-КЗН-044 и КС2-КЗН-045 свыше 14 календарных дней.',
     'RO-KZN-2026-202', FALSE,
     $doc$ДОСУДЕБНАЯ ПРЕТЕНЗИЯ № СПР-КЗН-2026/002
Кому: АО «КазаньПромИнвест». Сумма просроченного основного долга по актам КС2-КЗН-044 (95 000 ₽) и КС2-КЗН-045 (90 000 ₽) составляет 185 000 ₽. Начислена неустойка 0,1%/день (ст. 330 ГК РФ).$doc$),

    ('leg-6', 'branch-hq', NULL, 'ДОГ-СУБ-МСК-2026/004',
     'Договор субаренды (привлечения) техники частника с экипажем (ИП Громов Д. А.)', 'contract',
     'ИП Громов Дмитрий Алексеевич (Частник)', 'ooo_specialtech', 'active', '2026-07-02', 'Воронова Е. В. (Юрист)',
     640000, NULL, NULL, NULL, TRUE,
     $doc$ДОГОВОР ПРИВЛЕЧЕНИЯ (СУБАРЕНДЫ) СПЕЦТЕХНИКИ С ЭКИПАЖЕМ № ДОГ-СУБ-МСК-2026/004
Между ИП Громов Д. А. и ООО «SpecialTech». Закупочная ставка 2 200 ₽/м-ч без НДС (УСН), выплата в течение 5 банковских дней после оплаты конечным заказчиком, запрет прямого обхода клиентов в течение 12 месяцев (штраф 150 000 ₽).$doc$),

    ('leg-tpl-1', 'branch-hq', NULL, 'ШАБ-АРЕНДА-2026',
     'Шаблон: Полный договор аренды спецтехники с экипажем (Юр. лицо, ГК РФ гл. 34)', 'template',
     'Типовой шаблон (ЮЛ)', 'ooo_specialtech', 'active', '2026-01-15', 'Юридический отдел',
     0, NULL, NULL, NULL, TRUE,
     $doc$ДОГОВОР АРЕНДЫ СТРОИТЕЛЬНОЙ СПЕЦТЕХНИКИ С ЭКИПАЖЕМ № [НОМЕР ДОГОВОРА]
г. [ГОРОД] «[ДД]» [МЕСЯЦ] 2026 г. Ст. 632–641 ГК РФ, ЭСМ-7, УПД/ЭДО, ФНП № 461, ст. 431.2 ГК РФ, ст. 54.1 НК РФ.$doc$),

    ('leg-tpl-2', 'branch-hq', NULL, 'ШАБ-ПРЕТЕНЗИЯ-2026',
     'Шаблон: Досудебная претензия о взыскании долга, простоя и неустойки (ст. 4 АПК РФ)', 'template',
     'Типовой шаблон (Претензия)', 'ooo_specialtech', 'active', '2026-02-10', 'Юридический отдел',
     0, NULL, NULL, NULL, TRUE,
     $doc$ДОСУДЕБНАЯ ПРЕТЕНЗИЯ № [НОМЕР] (ч. 5 ст. 4 АПК РФ)
Взыскание основного долга по актам/простоям и неустойки 0,1%/день (ст. 330 ГК РФ), срок ответа 10 календарных дней.$doc$),

    ('leg-tpl-3', 'branch-hq', NULL, 'ШАБ-ФИЗЛИЦО-2026',
     'Шаблон: Договор-заявка на услуги спецтехники с физ. лицом (ИП, УСН без НДС)', 'template',
     'Типовой шаблон (ФЛ / ИП)', 'ip_specialtechnica', 'active', '2026-03-01', 'Юридический отдел',
     0, NULL, NULL, NULL, TRUE,
     $doc$ДОГОВОР-ЗАЯВКА НА ОКАЗАНИЕ УСЛУГ СПЕЦТЕХНИКОЙ № [НОМЕР]
ИП «SpecialTechnica» (УСН без НДС, гл. 39 ГК РФ, Закон № 2300-1, чек ФЗ-54, согласие ПДн ФЗ-152).$doc$),

    ('leg-tpl-4', 'branch-hq', NULL, 'ШАБ-СУБАРЕНДА-ЧАСТНИК-2026',
     'Шаблон: Договор субаренды (привлечения) техники частника (ИП / Самозанятый НПД)', 'template',
     'Типовой шаблон (Частник / Субаренда)', 'ooo_specialtech', 'active', '2026-07-05', 'Юридический отдел',
     0, NULL, NULL, NULL, TRUE,
     $doc$ДОГОВОР ПРИВЛЕЧЕНИЯ (СУБАРЕНДЫ) СПЕЦТЕХНИКИ С ЭКИПАЖЕМ № [НОМЕР]
Привлечение частного владельца (ИП или плательщик НПД по ФЗ № 422-ФЗ, чек «Мой налог», запрет обхода клиентов).$doc$);

INSERT INTO erp.legal_disputes (branch_id, contract_id, client_id, doc_date, claim_amount_rub, reason, status) VALUES
    ('branch-hq', 'leg-4', 3, '2026-07-10', 81600,
     'Отказ прораба подписывать 24 ч простоя при отсутствии ордера ОАТИ; приложены треки ГЛОНАСС и рапорт ЭСМ-7.', 'dispute'),
    ('branch-kzn', 'leg-5', 10, '2026-07-15', 185000,
     'Просрочка оплаты по подписанным актам КС2-КЗН-044 и КС2-КЗН-045 свыше 14 календарных дней.', 'dispute');

INSERT INTO erp.legal_history (id, document_id, document_number, document_title, action, actor_role, actor_name, details, created_at) VALUES
    ('lh-1', 'leg-4', 'СПР-МСК-2026/003', 'Спор по актированию 24 часов простоя экскаватора Komatsu PC210 (EXC-14)',
     'dispute_opened', 'lawyer', 'Воронова Е. В.', 'Сформирована досудебная претензия на 81 600 ₽, приложены треки ГЛОНАСС и ЭСМ-7.', '2026-07-19T10:15:00Z'),
    ('lh-2', 'leg-3', 'ДС-МСК-2026/014-1', 'Дополнительное соглашение о продлении смен и пересмотре тарифа перегона',
     'created', 'lawyer', 'Воронова Е. В.', 'Документ создан на участке MSK и направлен на согласование Top Manager.', '2026-07-18T16:40:00Z'),
    ('lh-3', 'leg-2', 'ДОГ-КЗН-2026/009', 'Договор аренды автокранов и самосвалов на трассе М-12 (ООО «ТатСтройМост»)',
     'saved_to_base', 'admin', 'Администратор системы', 'Договор сохранён в полную базу документов и синхронизирован с 1С.', '2026-07-16T12:20:00Z'),
    ('lh-4', 'leg-1', 'ДОГ-МСК-2026/014', 'Договор аренды спецтехники с экипажем №14 (ООО «Монолит-Строй»)',
     'exported', 'accountant', 'Главный бухгалтер', 'Выгрузка скан-копии и карточки договора для сверки расчётов (режим просмотра).', '2026-07-15T09:30:00Z');

INSERT INTO erp.rental_orders (
    id, branch_id, deal_id, contract_id, client_id, site_id, equipment_id, driver_id, order_number,
    client_name, client_type, has_contract, accounting_subject, operator_name, site_address,
    doc_date, end_date, planned_hours, actual_hours, hourly_rate, status, act_signed,
    paid_amount, total_amount, ks2_number, ks3_number, invoice_number, invoice_status
) VALUES
    ('ord-101', 'branch-hq', 'deal-1', 'leg-1', 1, 1, 'eq-1', 'drv-1',
     'RO-MSK-2026-101', 'ООО «Монолит-Строй»', 'legal_entity', TRUE, 'ooo_specialtech', 'Соколов В. П.',
     'Москва, Дмитровское ш., 82', '2026-10-05', '2026-11-15', 240, 194, 3400, 'active', FALSE,
     419600, 659600, 'КС2-МСК-101', 'КС3-МСК-101', 'СЧ-МСК-101', 'partially_paid'),
    ('ord-102', 'branch-hq', 'deal-2', NULL, 2, 2, 'eq-2', 'drv-2',
     'RO-MSK-2026-102', 'АО «Автодор-Инвест»', 'legal_entity', TRUE, 'ooo_specialtech', 'Кузнецов А. М.',
     'Калужская область, мостовой переход', '2026-10-01', '2026-11-30', 220, 182, 4800, 'active', TRUE,
     873600, 873600, 'КС2-МСК-102', 'КС3-МСК-102', 'СЧ-МСК-102', 'paid'),
    ('ord-103', 'branch-hq', 'deal-3', 'leg-4', 3, 3, 'eq-3', 'drv-3',
     'RO-MSK-2026-103', 'ООО «ГрандСтройИнвест»', 'legal_entity', TRUE, 'ooo_specialtech', 'Михайлов И. Р.',
     'Москва, пос. Московский, ТРЦ «Плаза»', '2026-10-10', '2026-11-10', 180, 176, 2900, 'active', FALSE,
     0, 510400, NULL, NULL, 'СЧ-МСК-103', 'overdue'),
    ('ord-104', 'branch-hq', NULL, NULL, 6, 4, 'eq-5', 'drv-5',
     'RO-MSK-2026-104', 'ООО «НерудТранс»', 'legal_entity', TRUE, 'ooo_specialtech', 'Григорьев С. М.',
     'Карьер «Волоколамский»', '2026-10-04', '2026-11-20', 200, 198, 2400, 'active', TRUE,
     350000, 475200, 'КС2-МСК-104', 'КС3-МСК-104', 'СЧ-МСК-104', 'partially_paid'),
    ('ord-kzn-201', 'branch-kzn', 'deal-kzn-1', 'leg-2', 9, 5, 'eq-kzn-1', 'drv-kzn-1',
     'RO-KZN-2026-201', 'ООО «ТатСтройМост»', 'legal_entity', TRUE, 'ooo_specialtech', 'Сафиуллин Р. Ф.',
     'г. Казань, трасса М-12, км 74', '2026-10-08', '2026-11-25', 200, 186, 3200, 'active', TRUE,
     595200, 595200, 'КС2-КЗН-201', 'КС3-КЗН-201', 'СЧ-КЗН-201', 'paid'),
    ('ord-kzn-202', 'branch-kzn', 'deal-kzn-2', 'leg-5', 10, 6, 'eq-kzn-2', 'drv-kzn-2',
     'RO-KZN-2026-202', 'АО «КазаньПромИнвест»', 'legal_entity', TRUE, 'ooo_specialtech', 'Галеев Д. Ш.',
     'г. Казань, Промпарк «Химград»', '2026-10-12', '2026-11-30', 180, 172, 3300, 'active', FALSE,
     372600, 567600, NULL, NULL, 'СЧ-КЗН-202', 'partially_paid'),
    ('ord-kzn-203', 'branch-kzn', NULL, NULL, 12, 7, 'eq-kzn-5', 'drv-kzn-5',
     'RO-KZN-2026-203', 'ООО «Иннополис-Строй»', 'legal_entity', TRUE, 'ooo_specialtech', 'Хасанов Р. И.',
     'РТ, Индустриальный парк «М-7 Лаишево»', '2026-10-15', '2026-11-28', 190, 178, 2900, 'active', TRUE,
     516200, 516200, 'КС2-КЗН-203', 'КС3-КЗН-203', 'СЧ-КЗН-203', 'paid');

INSERT INTO erp.cost_allocations_monthly (
    branch_id, equipment_id, period_month, period_year, revenue_rub,
    fuel_cost_rub, driver_salary_rub, repair_cost_rub, transport_cost_rub, subcontract_cost_rub, overheads_allocated_rub
) VALUES
    ('branch-hq', 'eq-1', 11, 2026, 659600, 186000, 106700, 68000, 25000, 38000, 45000),
    ('branch-hq', 'eq-2', 11, 2026, 873600, 160000, 127400, 32000, 35000, 0, 60000),
    ('branch-hq', 'eq-3', 11, 2026, 510400, 130000, 88000, 18000, 15000, 0, 35000),
    ('branch-hq', 'eq-4', 11, 2026, 303600, 92000, 50600, 145000, 30000, 0, 40000),
    ('branch-hq', 'eq-5', 11, 2026, 475200, 212000, 99000, 42000, 0, 45000, 32000),
    ('branch-hq', 'eq-6', 11, 2026, 546000, 207000, 105000, 28000, 0, 0, 34000),
    ('branch-hq', 'eq-7', 11, 2026, 513000, 146000, 95000, 22000, 18000, 0, 32000),
    ('branch-hq', 'eq-8', 11, 2026, 570400, 192000, 92000, 34000, 30000, 28000, 38000),
    ('branch-hq', 'eq-9', 11, 2026, 179200, 45000, 32000, 15000, 0, 0, 25000),
    ('branch-hq', 'eq-10', 11, 2026, 420000, 101000, 84000, 12000, 0, 0, 28000),
    ('branch-hq', 'eq-11', 11, 2026, 118800, 33000, 18000, 8000, 0, 0, 22000),
    ('branch-hq', 'eq-12', 11, 2026, 559000, 236000, 107500, 19000, 0, 36000, 34000),
    ('branch-kzn', 'eq-kzn-1', 11, 2026, 595200, 199400, 102300, 24000, 22000, 34000, 36000),
    ('branch-kzn', 'eq-kzn-2', 11, 2026, 567600, 156500, 94600, 16000, 0, 0, 32000),
    ('branch-kzn', 'eq-kzn-3', 11, 2026, 469200, 282000, 102000, 21000, 0, 29000, 29000),
    ('branch-kzn', 'eq-kzn-4', 11, 2026, 291200, 105500, 56000, 14000, 12000, 0, 24000),
    ('branch-kzn', 'eq-kzn-5', 11, 2026, 516200, 214000, 89000, 28000, 24000, 0, 31000);

INSERT INTO erp.onec_sync_logs (branch_id, accounting_subject, doc_date, entity_type, entity_id, onec_department_code, sync_status, response_payload) VALUES
    ('branch-hq', 'ooo_specialtech', '2026-11-02', 'closing_document', 'cdoc-ks2-1', 'ПОДР-МСК-01', 'synced', '{"1cRef":"КС2-МСК-101","ok":true}'::jsonb),
    ('branch-kzn', 'ooo_specialtech', '2026-11-02', 'closing_document', 'cdoc-ks2-kzn-1', 'ПОДР-КЗН-02', 'synced', '{"1cRef":"КС2-КЗН-201","ok":true}'::jsonb);

INSERT INTO erp.status_notification_settings (id) VALUES (1);

INSERT INTO erp.status_notifications (id, branch_id, doc_date, title, message, category, entity_label, channels, is_read) VALUES
    ('notif-1', 'branch-hq', '2026-11-02', 'Выставлен счёт СЧ-МСК-101', 'По заказу RO-MSK-2026-101 (ООО «Монолит-Строй») сформированы КС-2 и счёт.', 'invoice', 'RO-MSK-2026-101', ARRAY['erp','chat'], FALSE),
    ('notif-2', 'branch-kzn', '2026-11-02', 'Оплачен заказ RO-KZN-2026-201', 'Поступила 100% оплата от ООО «ТатСтройМост» (595 200 ₽).', 'payment_status', 'RO-KZN-2026-201', ARRAY['erp','max'], TRUE);

-- ----------------------------------------------------------------------------
-- 9. СМЕННЫЕ РАПОРТЫ (9), ПУТЕВЫЕ ЛИСТЫ, ТРАНЗАКЦИИ КАРТ, ЗАКРЫВАЮЩИЕ (forms)
-- ----------------------------------------------------------------------------
INSERT INTO forms.shift_reports (
    id, branch_id, order_id, deal_id, client_id, client_name, equipment_id, driver_id, card_id, card_last4, site_id,
    shift_number, doc_date, operator_name, driver_phone, site_name,
    work_start_time, work_end_time, relocation_hours, start_hours, end_hours, work_hours, downtime_hours, downtime_reason,
    mileage_km, trips_count, fuel_liters_added, fuel_hourly_calculated,
    payment_category, payment_amount_rub, subcontract_cost_rub,
    waybill_generated, waybill_number, photo_verified, status, anomaly_message, calculated_salary
) VALUES
    ('sh-409', 'branch-hq', 'ord-101', 'deal-1', 1, 'ООО «Монолит-Строй»',
     'eq-1', 'drv-1', 1, '4819', 1,
     'SH-MSK-409', '2026-11-02', 'Соколов В. П.', '+7 (916) 510-22-01', 'ЖК «Северный квартал»',
     '08:00', '22:00', 0, 5406, 5420, 14, 0, NULL,
     0, NULL, 280, 20, 'fuel_own_tank', 18200, 4200,
     TRUE, 'ПЛ-МСК-261102-409', TRUE, 'anomaly',
     'Подозрительная длительность смены: 14 ч при согласованной 10-часовой смене объекта. Расхождение с датчиком вибрации двигателя.', 7700),
    ('sh-410', 'branch-hq', 'ord-102', 'deal-2', 2, 'АО «Автодор-Инвест»',
     'eq-2', 'drv-2', 3, '1809', 2,
     'SH-MSK-410', '2026-11-02', 'Кузнецов А. М.', '+7 (926) 441-18-09', 'Мостовой переход р. Десна',
     '08:00', '18:00', 0, 4110, 4120, 10, 1.5, 'Ожидание подачи железобетонных балок тралом',
     34, NULL, 160, 16, 'fuel_own_tank', 10400, NULL,
     TRUE, 'ПЛ-МСК-261102-410', TRUE, 'approved', NULL, 7000),
    ('sh-411', 'branch-hq', 'ord-103', 'deal-3', 3, 'ООО «ГрандСтройИнвест»',
     'eq-3', 'drv-3', 5, '9014', 3,
     'SH-MSK-411', '2026-11-02', 'Михайлов И. Р.', '+7 (903) 782-90-14', 'Складской комплекс «Внуково»',
     '08:00', '18:00', 0, 3280, 3290, 10, 0, NULL,
     28, NULL, 135, 13.5, 'fuel_own_tank', 8775, NULL,
     TRUE, 'ПЛ-МСК-261102-411', TRUE, 'approved', NULL, 5000),
    ('sh-412', 'branch-hq', 'ord-104', NULL, 6, 'ООО «НерудТранс»',
     'eq-5', 'drv-5', 7, '7720', 4,
     'SH-MSK-412', '2026-11-02', 'Григорьев С. М.', '+7 (925) 319-77-20', 'Песчаный карьер «Волоколамский»',
     '07:00', '19:00', 0, 3828, 3840, 12, 3, 'Очередь под погрузку на экскаваторе карьера',
     264, 14, 310, 25.8, 'fuel_own_tank', 20150, 5500,
     TRUE, 'ПЛ-МСК-261102-412', FALSE, 'anomaly',
     'Превышение нормы расхода топлива на 32% (25.8 л/ч против нормы 19.5 л/ч). Нет фото талона АЗС.', 6000),
    ('sh-413', 'branch-hq', NULL, NULL, NULL, NULL,
     'eq-6', 'drv-6', 8, '1233', NULL,
     'SH-MSK-413', '2026-11-01', 'Попов Д. В.', '+7 (916) 890-12-33', 'Дублёр Кутузовского',
     '08:00', '18:00', 0, 4610, 4620, 10, 0, NULL,
     210, 12, 180, 18, 'fuel_own_tank', 11700, NULL,
     TRUE, 'ПЛ-МСК-261101-413', TRUE, 'approved', NULL, 5000),
    ('sh-414', 'branch-hq', NULL, NULL, NULL, NULL,
     'eq-7', 'drv-7', 9, '5681', NULL,
     'SH-MSK-414', '2026-11-01', 'Никитин Р. А.', '+7 (909) 244-56-81', 'Бетонный узел «ЕвроЦемент»',
     '08:00', '18:00', 0, 3940, 3950, 10, 0.5, NULL,
     12, NULL, 140, 14, 'fuel_own_tank', 9100, NULL,
     TRUE, 'ПЛ-МСК-261101-414', TRUE, 'approved', NULL, 5000),
    ('sh-kzn-101', 'branch-kzn', 'ord-kzn-201', 'deal-kzn-1', 9, 'ООО «ТатСтройМост»',
     'eq-kzn-1', 'drv-kzn-1', 13, '4401', 5,
     'SH-KZN-101', '2026-11-02', 'Сафиуллин Р. Ф.', '+7 (917) 250-44-01', 'Трасса М-12 (обход Казани)',
     '08:00', '18:00', 0, 3670, 3680, 10, 0, NULL,
     0, NULL, 165, 16.5, 'fuel_own_tank', 10725, 3800,
     TRUE, 'ПЛ-КЗН-261102-101', TRUE, 'approved', NULL, 5500),
    ('sh-kzn-102', 'branch-kzn', NULL, NULL, NULL, NULL,
     'eq-kzn-3', 'drv-kzn-3', 16, '3370', NULL,
     'SH-KZN-102', '2026-11-02', 'Мухаметшин А. Н.', '+7 (927) 609-33-70', 'Карьер «Сокуры» → Иннополис',
     '07:30', '19:30', 1, 2908, 2920, 12, 0, NULL,
     288, 12, 294, 24.5, 'fuel_own_tank', 19110, 4800,
     TRUE, 'ПЛ-КЗН-261102-102', TRUE, 'anomaly',
     'Превышение расхода ГСМ на +28.9% (24.5 л/ч при норме 19.0 л/ч). Зафиксирован Alert в логах, водитель уведомлён к отчёту до конца месяца.', 6500),
    ('sh-kzn-103', 'branch-kzn', 'ord-kzn-202', 'deal-kzn-2', 10, 'АО «КазаньПромИнвест»',
     'eq-kzn-2', 'drv-kzn-2', 15, '8815', 6,
     'SH-KZN-103', '2026-11-01', 'Галеев Д. Ш.', '+7 (987) 412-88-15', 'Промпарк «Химград»',
     '08:00', '18:00', 0, 2400, 2410, 10, 0.5, NULL,
     42, NULL, 140, 14, 'fuel_own_tank', 9100, NULL,
     TRUE, 'ПЛ-КЗН-261101-103', TRUE, 'approved', NULL, 7000);

INSERT INTO driver.driver_card_transactions (
    branch_id, card_id, driver_id, source_equipment_id, shift_report_id, client_id, order_id, deal_id,
    doc_date, payment_category, liters, amount_rub, reallocated_to_target, site_name, comment
) VALUES
    ('branch-hq', 1, 'drv-1', 'eq-1', 'sh-409', 1, 'ord-101', 'deal-1',
     '2026-11-02', 'fuel_own_tank', 280, 18200, FALSE, 'ЖК «Северный квартал»', 'Заправка по карте *4819 (смена SH-MSK-409)'),
    ('branch-hq', 7, 'drv-5', 'eq-5', 'sh-412', 6, 'ord-104', NULL,
     '2026-11-02', 'fuel_own_tank', 310, 20150, FALSE, 'Песчаный карьер «Волоколамский»', 'Превышение расхода ДТ +32% (карта *7720)'),
    ('branch-kzn', 13, 'drv-kzn-1', 'eq-kzn-1', 'sh-kzn-101', 9, 'ord-kzn-201', 'deal-kzn-1',
     '2026-11-02', 'fuel_own_tank', 165, 10725, FALSE, 'Трасса М-12 (обход Казани)', 'Заправка по карте *4401 (смена SH-KZN-101)'),
    ('branch-kzn', 16, 'drv-kzn-3', 'eq-kzn-3', 'sh-kzn-102', NULL, NULL, NULL,
     '2026-11-02', 'fuel_own_tank', 294, 19110, FALSE, 'Карьер «Сокуры» → Иннополис', 'Заправка по карте *3370 (смена SH-KZN-102)');

INSERT INTO forms.waybills (
    id, branch_id, shift_report_id, equipment_id, driver_id, waybill_number, doc_date,
    odometer_start_km, odometer_end_km, fuel_start_l, fuel_refueled_l, fuel_end_l
) VALUES
    (1, 'branch-hq', 'sh-409', 'eq-1', 'drv-1', 'ПЛ-МСК-261102-409', '2026-11-02', 0, 0, 140, 280, 140),
    (2, 'branch-hq', 'sh-412', 'eq-5', 'drv-5', 'ПЛ-МСК-261102-412', '2026-11-02', 41850, 42114, 120, 310, 120),
    (3, 'branch-kzn', 'sh-kzn-101', 'eq-kzn-1', 'drv-kzn-1', 'ПЛ-КЗН-261102-101', '2026-11-02', 0, 0, 110, 165, 110),
    (4, 'branch-kzn', 'sh-kzn-102', 'eq-kzn-3', 'drv-kzn-3', 'ПЛ-КЗН-261102-102', '2026-11-02', 29410, 29698, 95, 294, 95);

INSERT INTO forms.closing_documents (
    id, branch_id, kind, doc_number, doc_date, period_start, period_end, source_type, source_id,
    order_or_deal_number, client_name, client_inn, client_address, site_address, equipment_name, operator_name,
    work_description, unit_label, quantity, rate_rub, total_amount_rub, vat_amount_rub,
    accounting_subject, invoice_status, paid_amount_rub, content_text
) VALUES
    ('cdoc-ks2-1', 'branch-hq', 'ks2', 'КС2-МСК-101', '2026-11-02', '2026-10-05', '2026-11-02', 'order', 'ord-101',
     'RO-MSK-2026-101', 'ООО «Монолит-Строй»', '7713998877', '127474, г. Москва, Дмитровское ш., д. 82', 'Москва, Дмитровское ш., 82',
     'Komatsu PC210NLC-8', 'Соколов В. П.', 'Услуги экскаватора Komatsu PC210NLC-8 с экипажем', 'маш.-час',
     194, 3400, 659600, 109933.33, 'ooo_specialtech', NULL, NULL,
     'Унифицированная форма № КС-2 (ОКУД 0322005) — 194 м/ч на сумму 659 600,00 руб. в т.ч. НДС 20%.'),
    ('cdoc-ks3-1', 'branch-hq', 'ks3', 'КС3-МСК-101', '2026-11-02', '2026-10-05', '2026-11-02', 'order', 'ord-101',
     'RO-MSK-2026-101', 'ООО «Монолит-Строй»', '7713998877', '127474, г. Москва, Дмитровское ш., д. 82', 'Москва, Дмитровское ш., 82',
     'Komatsu PC210NLC-8', 'Соколов В. П.', 'Справка о стоимости выполненных работ и затрат № КС-3', 'маш.-час',
     194, 3400, 659600, 109933.33, 'ooo_specialtech', NULL, NULL,
     'Унифицированная форма № КС-3 (ОКУД 0322001) — стоимость работ 659 600,00 руб.'),
    ('cdoc-ks2-kzn-1', 'branch-kzn', 'ks2', 'КС2-КЗН-201', '2026-11-02', '2026-10-08', '2026-11-02', 'order', 'ord-kzn-201',
     'RO-KZN-2026-201', 'ООО «ТатСтройМост»', '1655998877', '420107, г. Казань, ул. Спартаковская, д. 119', 'г. Казань, трасса М-12, км 74',
     'Volvo EC220DL (Гусеничный)', 'Сафиуллин Р. Ф.', 'Услуги экскаватора Volvo EC220DL на М-12', 'маш.-час',
     186, 3200, 595200, 99200, 'ooo_specialtech', 'paid', 595200,
     'Унифицированная форма № КС-2 (ОКУД 0322005) — 186 м/ч на сумму 595 200,00 руб. Оплачено полностью.');

INSERT INTO forms.work_act_items (branch_id, closing_document_id, shift_report_id, waybill_id, equipment_id, quantity, rate_rub, line_amount_rub) VALUES
    ('branch-hq', 'cdoc-ks2-1', 'sh-409', 1, 'eq-1', 14, 3400, 47600),
    ('branch-kzn', 'cdoc-ks2-kzn-1', 'sh-kzn-101', 3, 'eq-kzn-1', 10, 3200, 32000);

-- ----------------------------------------------------------------------------
-- 10. АУДИТ ГСМ И АНОМАЛИИ (audit — 7 алертов + логи ГСМ)
-- ----------------------------------------------------------------------------
INSERT INTO audit.anomaly_alerts (
    id, branch_id, equipment_id, shift_report_id, severity, category, title, description,
    equipment_name, doc_date, impact_rubles, resolved
) VALUES
    ('ano-1', 'branch-hq', 'eq-1', 'sh-409', 'critical', 'shift',
     'Расхождение моточасов и длительности смены',
     'Машинист Соколов В. П. (Komatsu PC210, инв. EXC-14) указал 14 часов работы за смену 02.11, однако прораб подтверждает работу только до 19:00 (10 часов). Риск переплаты з/п и претензий заказчика.',
     'Komatsu PC210 (EXC-14)', '2026-11-02', 13600, FALSE),
    ('ano-2', 'branch-hq', 'eq-5', 'sh-412', 'critical', 'fuel',
     'Аномальный всплеск расхода ГСМ (+32%)',
     'Самосвал КАМАЗ 6520 (инв. DMP-04, водитель Григорьев С. М.): расход 25.8 л/час при утвержденном нормативе 19.5 л/час. Вероятен слив топлива либо неисправность ТНВД.',
     'КАМАЗ 6520 (DMP-04)', '2026-11-02', 18500, FALSE),
    ('ano-3', 'branch-hq', 'eq-3', NULL, 'warning', 'finance',
     'Критическая дебиторская задолженность > 20 дней',
     'ООО «ГрандСтройИнвест» задолжало 580 000 ₽ по актам за автокран КС-55713 (CRN-05). При этом автокран продолжает работать на их объекте ТРЦ «Плаза». Рекомендуется приостановка смен.',
     'Галичанин КС-55713 (CRN-05)', '2026-11-01', 580000, FALSE),
    ('ano-4', 'branch-hq', 'eq-4', NULL, 'warning', 'maintenance',
     'Приближение критического ТО-3 (осталось 10 моточасов)',
     'Гусеничный экскаватор Cat 320D (инв. EXC-04) выработал 240 моточасов. Превышение межсервисного интервала влечет снятие с гарантии на двигатель C7.1.',
     'Caterpillar 320D (EXC-04)', '2026-11-01', 95000, FALSE),
    ('ano-5', 'branch-hq', 'eq-2', 'sh-410', 'info', 'downtime',
     'Скрытый простой без актирования заказчику',
     'Автокран Liebherr LTM 1050 (CRN-02) простоял 14 часов из-за задержки поставки конструкций заказчиком. Акт технологического простоя не подписан у прораба.',
     'Liebherr LTM 1050 (CRN-02)', '2026-10-31', 67200, FALSE),
    ('ano-kzn-1', 'branch-kzn', 'eq-kzn-3', 'sh-kzn-102', 'critical', 'fuel',
     'Alert ГСМ +28.9% на КАМАЗ 6520 (Казань)',
     'Самосвал КАМАЗ 6520 (инв. KZN-DMP-01, водитель Мухаметшин А. Н.): расход 24.5 л/ч при норме 19.0 л/ч. Зафиксирован день в логах, водитель уведомлён к отчёту до конца месяца.',
     'КАМАЗ 6520 (KZN-DMP-01)', '2026-11-02', 14200, FALSE),
    ('ano-kzn-2', 'branch-kzn', 'eq-kzn-2', NULL, 'warning', 'maintenance',
     'Приближение ТО-2 автокрана XCMG 30т (осталось 38 м/ч)',
     'Автокран XCMG QY30K5-I (инв. KZN-CRN-01) на объекте Промпарк «Химград» приближается к регламентному ТО-2. Необходимо запланировать сервис на базе в Казани.',
     'XCMG QY30K5-I (KZN-CRN-01)', '2026-11-02', 45000, FALSE);

INSERT INTO audit.fuel_audit_logs (
    branch_id, equipment_id, shift_report_id, driver_id, doc_date,
    norm_liters, fact_liters, deviation_rub, driver_notified, driver_reported
) VALUES
    ('branch-hq', 'eq-5', 'sh-412', 'drv-5', '2026-11-02', 234, 310, 4940, TRUE, FALSE),
    ('branch-kzn', 'eq-kzn-3', 'sh-kzn-102', 'drv-kzn-3', '2026-11-02', 228, 294, 4290, TRUE, FALSE);

-- ----------------------------------------------------------------------------
-- 11. БАЗА ЗНАНИЙ RAG (10 документов + чанки + лог поиска)
-- ----------------------------------------------------------------------------
INSERT INTO rag.knowledge_documents (id, code, title, category, date_updated, excerpt, full_text, tags) VALUES
    ('doc-1', 'REG-OPS-01/2026', 'Регламент сдачи спецтехники в аренду и подписания актов (ЭДО / КС-2)', 'regulations', '2026-09-15',
     'Порядок передачи техники, ежедневного визирования путевых листов прорабом заказчика и выставления счетов.',
     $kb$1. ОБЩИЕ ПОЛОЖЕНИЯ
1.1. Техника передается заказчику на основании Договора аренды строительной техники с экипажем и Акта приема-передачи (Форма ОС-1).
1.2. Минимальная продолжительность оплачиваемой смены составляет 8 машино-часов (7 часов работы + 1 час подачи техники в черте города).
1.3. При перебазировке за МКАД доставка тяжелой техники (экскаваторы, бульдозеры) тралом оплачивается заказчиком в оба конца в полном объеме до выезда с базы.
2. ПОРЯДОК УЧЕТА РАБОЧЕГО ВРЕМЕНИ
2.1. Машинист обязан ежедневно в конце смены предъявить сменный рапорт ЭСМ-7 представителю Заказчика.
2.2. Простой по вине Заказчика оплачивается по ставке 100% от базового почасового тарифа.$kb$,
     ARRAY['аренда', 'акты', 'КС-2', 'регламент']),
    ('doc-2', 'NORM-FUEL-2026', 'Утвержденные нормы расхода ГСМ и коэффициенты условий работы', 'fuel_norms', '2026-10-01',
     'Нормативы часового расхода дизельного топлива для экскаваторов, кранов, погрузчиков и самосвалов.',
     $kb$НОРМАТИВЫ РАСХОДА ТОПЛИВА (л/машино-час):
- Экскаваторы гусеничные 20-22 т (Komatsu PC210, Cat 320, Hyundai 220): базовая норма 16.5 - 18 л/ч (тяжелое копание K = 1.15 до 20.7 л/ч).
- Автокраны 25 т (Галичанин, Ивановец): крановая работа 13 - 14.5 л/ч, пробег 38 л / 100 км.
- Автокраны 50 т (Liebherr LTM 1050): 15.5 - 17 л/ч.
- Самосвалы 20 м³ (КАМАЗ 6520, Scania P380): в карьере 18 - 20 л/ч, трасса 42 л / 100 км.
ПРИМЕЧАНИЕ: Расхождение более чем на 10% формирует Alert для отчёта водителя к закрытию месяца (неблокирующий аудит).$kb$,
     ARRAY['ГСМ', 'топливо', 'нормы', 'дизель']),
    ('doc-3', 'PAY-RULES-2026', 'Положение о сдельной оплате труда машинистов и штрафных санкциях', 'payroll', '2026-08-20',
     'Тарифная сетка оплаты машинистов кранов, экскаваторов и водителей самосвалов за смену.',
     $kb$ТАРИФНАЯ СЕТКА МАШИНИСТОВ (руб/час чистыми):
- Машинист автокрана 50т: 700 ₽/час.
- Машинист автокрана 25т: 500 ₽/час.
- Машинист гусеничного экскаватора: 550 ₽/час (гидромолот +150 ₽/ч).
- Водитель самосвала 20-26 м³: 500 ₽/час.
- Машинист автовышки: 500 ₽/час.
ДЕПРЕМИРОВАНИЕ: Несвоевременная передача ЭСМ-7 > 24 ч — 1 000 ₽; подтвержденный слив ГСМ — 2-кратное удержание; отключение GPS — 5 000 ₽.$kb$,
     ARRAY['зарплата', 'табель', 'машинисты', 'штрафы']),
    ('doc-4', 'MAINT-CYCLE-2026', 'Регламент планового технического обслуживания (ТО-1, ТО-2, ТО-3)', 'maintenance', '2026-07-10',
     'Периодичность техобслуживания техники по наработке моточасов и обязательный состав работ.',
     $kb$ИНТЕРВАЛЫ ОБСЛУЖИВАНИЯ:
1. ЕО — ежесменный осмотр, смазка и шприцевание.
2. ТО-1 (250 м/ч) — замена моторного масла и фильтров.
3. ТО-2 (500 м/ч) — ТО-1 + гидравлические фильтры и ходовая часть.
4. ТО-3 (1000 м/ч) — полная замена масла HVLP 46, антифриза, регулировка клапанов ДВС.$kb$,
     ARRAY['ТО', 'ремонт', 'моточасы', 'сервис']),
    ('doc-5', 'CONTRACT-STD-2026', 'Типовой договор аренды спецтехники с экипажем (редакция 2026)', 'contracts', '2026-07-15',
     'Основные положения и полный текст типового договора аренды строительной техники с экипажем в соответствии с ГК РФ.',
     $kb$Типовой договор аренды строительной техники с экипажем (ст. 632–641 ГК РФ): минимальная смена 8 м/ч, переработка с шагом 30 минут, простой по вине Арендатора — 100% тарифа (ст. 614, 781 ГК РФ), УПД/КС-2/ЭСМ-7 по ЭДО в течение 3 рабочих дней, оплата 5 банковских дней, пени 0,1%/день (ст. 330 ГК РФ), претензионный порядок 10 дней (ч. 5 ст. 4 АПК РФ).$kb$,
     ARRAY['договор', 'аренда', 'экипаж', 'закрытие смен']),
    ('doc-6', 'DISPUTE-REG-2026', 'Регламент урегулирования споров, претензий и дебиторской задолженности', 'disputes', '2026-07-18',
     'Порядок разбора разногласий по часам работы, простою, качеству работ, актам сверки и претензионной работе.',
     $kb$ПОРЯДОК УРЕГУЛИРОВАНИЯ СПОРОВ:
1. Основанием корректировки часов служит выгрузка GPS/ГЛОНАСС, данные телеметрии CAN/ДУТ и фотофиксация сменного рапорта.
2. Срок рассмотрения отказа от ЭСМ-7 — 2 рабочих дня.
3. При просрочке оплаты > 10 дней направляется досудебная претензия и приостанавливается подача техники (ст. 328 ГК РФ).$kb$,
     ARRAY['споры', 'претензии', 'простой', 'арбитраж']),
    ('kb-tpl-1', 'ШАБ-АРЕНДА-2026', 'Шаблон: Полный договор аренды спецтехники с экипажем (Юр. лицо, ГК РФ гл. 34)', 'templates', '2026-07-01',
     'Готовый к заполнению шаблон договора с ЮЛ (ОСНО, НДС 20%, ЭСМ-7, УПД/ЭДО, ФНП № 461, ст. 431.2 ГК РФ, ст. 54.1 НК РФ).',
     $kb$Шаблон договора аренды строительной спецтехники с экипажем для юридических лиц на ОСНО (НДС 20%), включая ППРк и аттестованных стропальщиков (Приказ Ростехнадзора № 461), налоговую оговорку (ст. 54.1 НК РФ) и арбитражную оговорку.$kb$,
     ARRAY['шаблон', 'договор', 'юрлицо', 'ГК РФ']),
    ('kb-tpl-2', 'ШАБ-ПРЕТЕНЗИЯ-2026', 'Шаблон: Досудебная претензия о взыскании долга, простоя и неустойки (ст. 4 АПК РФ)', 'templates', '2026-07-05',
     'Типовая досудебная претензия (ч. 5 ст. 4 АПК РФ) для взыскания задолженности по УПД/КС-2, простоя и пени по ст. 330 ГК РФ.',
     $kb$Типовая досудебная претензия в порядке ч. 5 ст. 4 АПК РФ с расчётом основного долга по ЭСМ-7 / КС-2, технологического простоя (ст. 614, 781 ГК РФ) и неустойки 0,1% в день (ст. 330 ГК РФ).$kb$,
     ARRAY['шаблон', 'претензия', 'АПК РФ', 'неустойка']),
    ('kb-tpl-3', 'ШАБ-ФИЗЛИЦО-2026', 'Шаблон: Договор-заявка на услуги спецтехники с физ. лицом (ИП, УСН без НДС)', 'templates', '2026-07-05',
     'Шаблон для физических лиц через ИП «SpecialTechnica» (УСН, гл. 39 ГК РФ, Закон № 2300-1, чек ФЗ-54, согласие ПДн ФЗ-152).',
     $kb$Шаблон договора-заявки для физических лиц через ИП «SpecialTechnica» (УСН без НДС), предоплата или СБП с кассовым чеком ФЗ № 54-ФЗ и согласием на обработку персональных данных по ФЗ № 152-ФЗ.$kb$,
     ARRAY['шаблон', 'физлицо', 'ИП', 'ФЗ-152']),
    ('kb-tpl-4', 'ШАБ-СУБАРЕНДА-ЧАСТНИК-2026', 'Шаблон: Договор субаренды (привлечения) техники частника (ИП / Самозанятый НПД)', 'templates', '2026-07-18',
     'Шаблон привлечения частного владельца со своей техникой (ст. 632–641 ГК РФ, ФЗ № 422-ФЗ НПД, запрет обхода клиентов).',
     $kb$Шаблон договора субаренды техники частника (ИП или плательщик НПД по ФЗ № 422-ФЗ), расчёт по ЭСМ-7 без НДС, обязательный чек «Мой налог» и штраф за прямой обход клиентов 150 000 ₽.$kb$,
     ARRAY['шаблон', 'субаренда', 'частник', 'НПД']);

INSERT INTO rag.document_chunks (document_id, chunk_index, content, token_count, metadata) VALUES
    ('doc-1', 0, 'Минимальная оплачиваемая смена составляет 8 машино-часов. Простой по вине Заказчика оплачивается 100% базового тарифа при наличии акта или данных ГЛОНАСС.', 42, '{"code":"REG-OPS-01/2026"}'::jsonb),
    ('doc-2', 0, 'Нормативы расхода ДТ: экскаватор 20-22т — 16.5-18.0 л/ч, автокран 25т — 13.0-14.5 л/ч, автокран 50т — 15.5-17.0 л/ч, самосвал 20м3 — 18.0-20.0 л/ч. Превышение >10% формирует неблокирующий Alert.', 58, '{"code":"NORM-FUEL-2026"}'::jsonb),
    ('doc-3', 0, 'Ставки машинистов: кран 50т — 700 руб/ч, кран 25т — 500 руб/ч, экскаватор — 550 руб/ч, самосвал — 500 руб/ч, автовышка — 500 руб/ч.', 38, '{"code":"PAY-RULES-2026"}'::jsonb),
    ('doc-6', 0, 'Досудебная претензия по ч. 5 ст. 4 АПК РФ направляется при просрочке >10 дней или отказе от подписания простоя, подтверждённого ГЛОНАСС.', 40, '{"code":"DISPUTE-REG-2026"}'::jsonb);

INSERT INTO rag.retrieval_logs (branch_id, agent_type, query_text, top_k, matched_chunk_ids) VALUES
    ('branch-hq', 'fuel_auditor', 'норма расхода топлива самосвал КАМАЗ 6520', 3, ARRAY[]::BIGINT[]);

-- ----------------------------------------------------------------------------
-- 12. ПОЛЬЗОВАТЕЛИ (7), RBAC, НАСТРОЙКИ АДМИНА И РЕЕСТР 56 ТАБЛИЦ (meta)
-- ----------------------------------------------------------------------------
INSERT INTO meta.users (id, branch_id, email, hashed_password, full_name, role, phone) VALUES
    (1, 'branch-hq', 'admin@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Михаил Семенов (Администратор)', 'admin', '+7 (999) 111-22-33'),
    (2, NULL, 'director@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Воронов И. В. (Руководитель / Директор)', 'top_manager', '+7 (999) 222-33-44'),
    (3, 'branch-hq', 'fm.msk@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Орлов П. С. (Fleet Manager МСК)', 'fleet_manager', '+7 (495) 700-12-01'),
    (4, 'branch-kzn', 'fm.kzn@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Волков И. А. (Fleet Manager КЗН)', 'fleet_manager', '+7 (843) 290-45-18'),
    (5, 'branch-hq', 'lawyer@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Воронова Е. В. (Юрист)', 'lawyer', '+7 (999) 444-55-66'),
    (6, 'branch-hq', 'accountant@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Кузнецова О. В. (Бухгалтер)', 'accountant', '+7 (999) 333-44-55'),
    (7, 'branch-hq', 'sokolov.driver@specialtech.ru', '$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u', 'Соколов В. П. (Машинист)', 'driver', '+7 (916) 510-22-01');

INSERT INTO meta.role_access_policies (role_code, label, description, pages, fields) VALUES
    ('admin', 'Администратор (Admin)', 'Полный доступ ко всем блокам, настройкам LLM, базам, ролям и подтверждению смен',
     '{"dashboard":"edit","fleet_manager":"edit","fleet":"edit","rentals":"edit","crm":"edit","timesheets":"edit","chat":"edit","ai_analyst":"edit","contracts":"edit","knowledge":"edit","branches":"edit","admin_panel":"edit","integrations_1c":"edit"}'::jsonb,
     '{"canViewFinancialMargin":true,"canEditPayroll":true,"canApproveShifts":true,"canViewDriverMaxPhones":true,"canEditKnowledgeBase":true,"canAccessFixedCostsTable":true,"canAccessVariableCostsTable":true}'::jsonb),
    ('top_manager', 'Топ-менеджер / Директор', 'Управленческая аналитика по всем участкам, изменение CRM, договоров и утверждение',
     '{"dashboard":"edit","fleet_manager":"edit","fleet":"edit","rentals":"edit","crm":"edit","timesheets":"edit","chat":"edit","ai_analyst":"edit","contracts":"edit","knowledge":"view","branches":"edit","admin_panel":"view","integrations_1c":"view"}'::jsonb,
     '{"canViewFinancialMargin":true,"canEditPayroll":true,"canApproveShifts":true,"canViewDriverMaxPhones":true,"canEditKnowledgeBase":true,"canAccessFixedCostsTable":true,"canAccessVariableCostsTable":true}'::jsonb),
    ('fleet_manager', 'Fleet Manager (Нач. участка)', 'Операционное управление участком, CRM, путевые листы, табель и Бот MAX',
     '{"dashboard":"view","fleet_manager":"edit","fleet":"edit","rentals":"edit","crm":"edit","timesheets":"edit","chat":"edit","ai_analyst":"view","contracts":"view","knowledge":"view","branches":"edit","admin_panel":"hidden","integrations_1c":"hidden"}'::jsonb,
     '{"canViewFinancialMargin":false,"canEditPayroll":true,"canApproveShifts":true,"canViewDriverMaxPhones":true,"canEditKnowledgeBase":false,"canAccessFixedCostsTable":false,"canAccessVariableCostsTable":true}'::jsonb),
    ('lawyer', 'Юрист (Lawyer)', 'Реестр договоров, история, шаблоны, споры и публикация в базу знаний',
     '{"dashboard":"view","fleet_manager":"hidden","fleet":"view","rentals":"view","crm":"view","timesheets":"view","chat":"view","ai_analyst":"edit","contracts":"edit","knowledge":"edit","branches":"view","admin_panel":"hidden","integrations_1c":"hidden"}'::jsonb,
     '{"canViewFinancialMargin":false,"canEditPayroll":false,"canApproveShifts":false,"canViewDriverMaxPhones":false,"canEditKnowledgeBase":true,"canAccessFixedCostsTable":false,"canAccessVariableCostsTable":false}'::jsonb),
    ('accountant', 'Бухгалтер (Accountant)', 'Просмотр договоров и счетов, закрытие актов, 1С интеграция и экспорт табелей',
     '{"dashboard":"view","fleet_manager":"hidden","fleet":"view","rentals":"edit","crm":"view","timesheets":"view","chat":"view","ai_analyst":"view","contracts":"view","knowledge":"view","branches":"view","admin_panel":"hidden","integrations_1c":"edit"}'::jsonb,
     '{"canViewFinancialMargin":true,"canEditPayroll":false,"canApproveShifts":false,"canViewDriverMaxPhones":false,"canEditKnowledgeBase":false,"canAccessFixedCostsTable":true,"canAccessVariableCostsTable":true}'::jsonb),
    ('driver', 'Машинист / Водитель', 'Регистрация смены (ЭСМ-7), корпоративный чат и просмотр своего табеля',
     '{"dashboard":"hidden","fleet_manager":"hidden","fleet":"hidden","rentals":"hidden","crm":"hidden","timesheets":"view","chat":"edit","ai_analyst":"hidden","contracts":"hidden","knowledge":"view","branches":"hidden","admin_panel":"hidden","integrations_1c":"hidden"}'::jsonb,
     '{"canViewFinancialMargin":false,"canEditPayroll":false,"canApproveShifts":false,"canViewDriverMaxPhones":true,"canEditKnowledgeBase":false,"canAccessFixedCostsTable":false,"canAccessVariableCostsTable":false}'::jsonb);

INSERT INTO meta.system_admin_config (
    id, tables_config, llm_config, rag_config, telemetry_sensors_config, admin_confirmation_allowed
) VALUES (
    1,
    '{
      "fleet":{"label":"Парк спецтехники","density":"normal","pageSize":20,"allowExcelExport":true,"showBranchCode":true,"availableColumns":["Инв. № и модель","Гос. номер / VIN","Участок","Статус","Текущий объект","Моточасы","Выручка / Маржа","До ТО"],"visibleColumns":["Инв. № и модель","Гос. номер / VIN","Участок","Статус","Текущий объект","Моточасы","Выручка / Маржа","До ТО"]},
      "rentals":{"label":"Аренда и Объекты (КС-2)","density":"normal","pageSize":20,"allowExcelExport":true,"showBranchCode":true,"availableColumns":["Договор / Заказчик","Техника / Машинист","Объект","План / Факт часов","Сумма заказа","Оплата / Долг","Акт КС-2"],"visibleColumns":["Договор / Заказчик","Техника / Машинист","Объект","План / Факт часов","Сумма заказа","Оплата / Долг","Акт КС-2"]},
      "timesheets":{"label":"Табели выходов и Смены (ЭСМ-7)","density":"compact","pageSize":25,"allowExcelExport":true,"showBranchCode":true,"availableColumns":["Рапорт / Путевой лист","Машинист (ФИО)","Телефон (MAX)","Привязанная техника","Часы / Перегон / Простой","ГСМ и Корп. карта","З/П машиниста","Статус"],"visibleColumns":["Рапорт / Путевой лист","Машинист (ФИО)","Телефон (MAX)","Привязанная техника","Часы / Перегон / Простой","ГСМ и Корп. карта","З/П машиниста","Статус"]},
      "contracts":{"label":"Договора и Споры (Юрист)","density":"normal","pageSize":20,"allowExcelExport":true,"showBranchCode":true,"availableColumns":["Номер документа","Вид / Категория","Контрагент","Субъект 1С","Сумма договора / спора","Статус","База знаний"],"visibleColumns":["Номер документа","Вид / Категория","Контрагент","Субъект 1С","Сумма договора / спора","Статус","База знаний"]},
      "crm":{"label":"CRM и Воронка продаж","density":"normal","pageSize":15,"allowExcelExport":true,"showBranchCode":true,"availableColumns":["Контрагент","Участок / 1С","Техника и Машинист","Объём и Ставка","Сумма сделки","Задолженность"],"visibleColumns":["Контрагент","Участок / 1С","Техника и Машинист","Объём и Ставка","Сумма сделки","Задолженность"]}
    }'::jsonb,
    '{
      "provider":"gemini_proxy",
      "model":"gemini-4-hydrogen",
      "proxyEndpoint":"/api/v1/ai/query",
      "serverTokenEnvVar":"GEMINI_API_KEY",
      "maxOutputTokens":4096,
      "contextWindowTokens":128000,
      "thinkingTokenBudget":1024,
      "temperature":0.2,
      "topP":0.9,
      "timeoutSec":30,
      "responseFormat":"json",
      "systemInstructionSuffix":"Учитывай изоляцию участков, разделение субъектов 1С (ООО «SpecialTech» и ИП «SpecialTechnica») и актуальные нормы ГСМ."
    }'::jsonb,
    '{
      "storageMode":"local_hybrid",
      "vectorEngine":"faiss_hnsw",
      "embeddingModel":"text-embedding-004",
      "chunkSizeTokens":512,
      "chunkOverlapTokens":64,
      "topK":5,
      "minSimilarity":0.72,
      "autoReindexOnSave":true,
      "indexedCategories":["regulations","fuel_norms","payroll","maintenance","contracts","templates","disputes"],
      "lastIndexedAt":"2026-11-19 09:00"
    }'::jsonb,
    '{
      "enabled":true,
      "provider":"wialon_ips",
      "protocol":"wialon_ips_v2",
      "endpointUrl":"https://telematics.specialtech.local/api/v2",
      "serverPort":20332,
      "pollIntervalSec":30,
      "serverTokenEnvVar":"GLONASS_API_TOKEN",
      "lastSyncAt":"2026-11-22 08:50",
      "sensors":{"gnssPosition":true,"fuelLevelDut":true,"canBusHourMeter":true,"ignitionAndPto":true,"axleLoadWeight":true,"boomTiltAndSafety":true,"hydraulicAndEngineTemp":true},
      "fuelDrainThresholdLiters":15,
      "fuelRefuelThresholdLiters":20,
      "hourMeterTolerancePercent":8,
      "geofenceRadiusMeters":250,
      "idleEngineAlertMinutes":30,
      "autoMatchShiftHoursWithCan":true,
      "autoFlagFuelAnomaly":true,
      "sendAlertsToOperationalChat":true,
      "equipmentBindings":{
        "eq-1":{"trackerImei":"864290041120911","dutEnabled":true,"canEnabled":true,"status":"online"},
        "eq-2":{"trackerImei":"864290041120922","dutEnabled":true,"canEnabled":true,"status":"online"},
        "eq-3":{"trackerImei":"864290041120933","dutEnabled":true,"canEnabled":false,"status":"online"},
        "eq-5":{"trackerImei":"864290041120955","dutEnabled":true,"canEnabled":true,"status":"online"}
      }
    }'::jsonb,
    TRUE
);

INSERT INTO meta.table_registry (schema_name, table_name, full_table_name, contour, hierarchy_slice, description) VALUES
    ('branch', 'branches', 'branch.branches', 'Участки', 'Справочник', 'Участки и филиалы парка'),
    ('branch', 'branch_document_flows', 'branch.branch_document_flows', 'Участки', 'По участку', 'Префиксы документов и код подразделения 1С'),
    ('branch', 'branch_fixed_overheads', 'branch.branch_fixed_overheads', 'Участки', 'По участку', '5 категорий постоянных расходов участка'),
    ('branch', 'branch_overhead_details', 'branch.branch_overhead_details', 'Участки', 'По статье', 'Детализация постоянных расходов'),
    ('branch', 'branch_period_ledgers', 'branch.branch_period_ledgers', 'Участки', 'Участок -> Месяц -> Год', 'Учётные периоды участка'),
    ('customer', 'clients', 'customer.clients', 'Заказчик', 'По участку', 'Карточки заказчиков ЮЛ и ФЛ'),
    ('customer', 'client_contacts', 'customer.client_contacts', 'Заказчик', 'Справочник', 'Контактные лица и ID в боте MAX'),
    ('customer', 'construction_sites', 'customer.construction_sites', 'Заказчик', 'По участку', 'Строительные объекты и геозоны'),
    ('customer', 'client_balances_monthly', 'customer.client_balances_monthly', 'Заказчик', 'Участок -> Месяц -> Год', 'Помесячное сальдо расчётов'),
    ('fleet', 'equipment_categories', 'fleet.equipment_categories', 'Техника', 'Справочник', 'Типы спецтехники'),
    ('fleet', 'equipment', 'fleet.equipment', 'Техника', 'По участку', 'Паспорта техники и ежемесячная экономика'),
    ('fleet', 'equipment_tariffs', 'fleet.equipment_tariffs', 'Техника', 'По технике', 'Ставки и нормы ГСМ'),
    ('fleet', 'equipment_telemetry_daily', 'fleet.equipment_telemetry_daily', 'Техника', 'Участок -> День -> Месяц -> Год', 'Суточная телеметрия ГЛОНАСС/ДУТ/CAN'),
    ('fleet', 'equipment_telemetry_bindings', 'fleet.equipment_telemetry_bindings', 'Техника', 'По технике', 'Привязка IMEI трекеров, ДУТ и CAN-шины'),
    ('maintenance', 'service_schedules', 'maintenance.service_schedules', 'ТО и ремонт', 'По технике', 'Регламенты ТО по моточасам'),
    ('maintenance', 'maintenance_logs', 'maintenance.maintenance_logs', 'ТО и ремонт', 'Участок -> День -> Месяц -> Год', 'Журнал плановых ТО и ремонтов'),
    ('maintenance', 'spare_parts_usage', 'maintenance.spare_parts_usage', 'ТО и ремонт', 'Участок -> День -> Месяц -> Год', 'Учёт запчастей и узлов'),
    ('driver', 'drivers', 'driver.drivers', 'Водитель', 'По участку', 'Водители, телефоны MAX, смены 1/2'),
    ('driver', 'driver_equipment_bindings', 'driver.driver_equipment_bindings', 'Водитель', 'По участку', 'Закрепление за техникой и замены'),
    ('driver', 'driver_timesheet_days', 'driver.driver_timesheet_days', 'Водитель', 'Участок -> День -> Месяц -> Год', 'Дневной табель Я/Н/В/Б/О'),
    ('driver', 'driver_cards', 'driver.driver_cards', 'Водитель', 'По участку', 'Корпоративные карты подотчёта водителей (last4, лимит)'),
    ('driver', 'driver_card_transactions', 'driver.driver_card_transactions', 'Водитель', 'Участок -> День -> Месяц -> Год', 'Подотчёт по картам (участок + техника + заказчик/смена), ГСМ, переливы, запчасти'),
    ('driver', 'driver_payroll_monthly', 'driver.driver_payroll_monthly', 'Водитель', 'Участок -> Месяц -> Год', 'Помесячный расчёт ЗП и подотчёта'),
    ('subrent', 'private_contractors', 'subrent.private_contractors', 'Субаренда', 'По участку', 'Частники и партнёры со своей техникой'),
    ('subrent', 'subrent_contracts', 'subrent.subrent_contracts', 'Субаренда', 'Участок -> День -> Месяц -> Год', 'Договоры субаренды с частником'),
    ('subrent', 'subrent_equipment', 'subrent.subrent_equipment', 'Субаренда', 'По подрядчику', 'Привлечённая техника и дельта'),
    ('subrent', 'subrent_shifts', 'subrent.subrent_shifts', 'Субаренда', 'Участок -> День -> Месяц -> Год', 'Смены привлечённой техники'),
    ('subrent', 'subrent_settlements', 'subrent.subrent_settlements', 'Субаренда', 'Участок -> Месяц -> Год', 'Взаиморасчёты с частниками'),
    ('crm', 'deals', 'crm.deals', 'CRM', 'Участок -> День -> Месяц -> Год', 'Воронка сделок, архив 48 ч, закрывающие флаги'),
    ('crm', 'deal_shift_logs', 'crm.deal_shift_logs', 'CRM', 'Участок -> День -> Месяц -> Год', 'Закрытие смен по заявке CRM (до 2 в день)'),
    ('crm', 'deal_stage_history', 'crm.deal_stage_history', 'CRM', 'Журнал', 'История переходов стадий CRM'),
    ('crm', 'client_communications', 'crm.client_communications', 'CRM', 'Участок -> День -> Месяц -> Год', 'Операционный чат, бот MAX и вложения'),
    ('crm', 'deal_confirmations', 'crm.deal_confirmations', 'CRM', 'Участок -> День -> Месяц -> Год', 'Подтверждения смен и объёмов'),
    ('crm', 'max_customer_bot_configs', 'crm.max_customer_bot_configs', 'CRM', 'По участку', 'Настройки клиентского бота MAX'),
    ('erp', 'accounting_subjects', 'erp.accounting_subjects', 'ERP / 1С', 'Справочник', 'Субъекты 1С (ООО и ИП) и правила маршрутизации'),
    ('erp', 'contracts', 'erp.contracts', 'ERP / Юрист (общий контур)', 'Единый реестр (фильтр по участку опционален)', 'Общий юридический реестр: договоры, допсоглашения, споры, шаблоны'),
    ('erp', 'legal_disputes', 'erp.legal_disputes', 'ERP / Юрист (общий контур)', 'Единый реестр (фильтр по участку опционален)', 'Споры и претензии с заказчиками'),
    ('erp', 'legal_history', 'erp.legal_history', 'ERP / Юрист', 'Журнал', 'Неизменяемая история действий юриста'),
    ('erp', 'rental_orders', 'erp.rental_orders', 'ERP', 'Участок -> День -> Месяц -> Год', 'Заказы-наряды и оплаты'),
    ('erp', 'cost_allocations_monthly', 'erp.cost_allocations_monthly', 'ERP', 'Участок -> Месяц -> Год', 'Помесячная юнит-экономика техники'),
    ('erp', 'onec_sync_logs', 'erp.onec_sync_logs', 'ERP / 1С', 'Участок -> День -> Месяц -> Год', 'Логи выгрузки в 1С OData/REST'),
    ('erp', 'status_notification_settings', 'erp.status_notification_settings', 'ERP', 'Системный', 'Настройки уведомлений по документам/оплатам'),
    ('erp', 'status_notifications', 'erp.status_notifications', 'ERP', 'Участок -> День -> Месяц -> Год', 'Лента уведомлений статусов'),
    ('forms', 'shift_reports', 'forms.shift_reports', 'Первичные формы', 'Участок -> День -> Месяц -> Год', 'Форма 1 — Сменные рапорты ЭСМ-7 и поток MAX-бота водителя (техника + карта + заказчик)'),
    ('forms', 'waybills', 'forms.waybills', 'Первичные формы', 'Участок -> День -> Месяц -> Год', 'Форма 2 — Путевые листы'),
    ('forms', 'closing_documents', 'forms.closing_documents', 'Первичные формы', 'Участок -> День -> Месяц -> Год', 'Форма 3 — Акт, КС-2 ОКУД 0322005, КС-3 ОКУД 0322001, Счёт'),
    ('forms', 'work_act_items', 'forms.work_act_items', 'Первичные формы', 'Детализация', 'Строки закрывающих документов'),
    ('audit', 'anomaly_alerts', 'audit.anomaly_alerts', 'Аудит ГСМ', 'Участок -> День -> Месяц -> Год', 'Алерты отклонений ГСМ, простоев и долгов'),
    ('audit', 'fuel_audit_logs', 'audit.fuel_audit_logs', 'Аудит ГСМ', 'Участок -> День -> Месяц -> Год', 'Дневные логи отклонений ГСМ'),
    ('rag', 'knowledge_documents', 'rag.knowledge_documents', 'RAG База знаний', 'Справочник', 'Регламенты, нормы ГСМ, шаблоны'),
    ('rag', 'document_chunks', 'rag.document_chunks', 'RAG База знаний', 'Векторный индекс', 'Чанки и эмбеддинги 768d'),
    ('rag', 'retrieval_logs', 'rag.retrieval_logs', 'RAG База знаний', 'Журнал', 'Логи поиска RAG'),
    ('meta', 'users', 'meta.users', 'Администрирование', 'По участку', 'Учётные записи сотрудников'),
    ('meta', 'role_access_policies', 'meta.role_access_policies', 'Администрирование', 'Справочник', 'Матрица RBAC (6 ролей)'),
    ('meta', 'system_admin_config', 'meta.system_admin_config', 'Администрирование', 'Системный', 'Настройки таблиц, LLM, RAG, ГЛОНАСС/ДУТ/CAN'),
    ('meta', 'table_registry', 'meta.table_registry', 'Администрирование', 'Каталог БД', 'Реестр всех таблиц БД');


-- ----------------------------------------------------------------------------
-- 13. СИНХРОНИЗАЦИЯ СЧЁТЧИКОВ IDENTITY (чтобы новые INSERT не конфликтовали с ID)
-- ----------------------------------------------------------------------------
SELECT setval(pg_get_serial_sequence('branch.branch_document_flows', 'id'), COALESCE((SELECT MAX(id) FROM branch.branch_document_flows), 1), (SELECT EXISTS (SELECT 1 FROM branch.branch_document_flows)));
SELECT setval(pg_get_serial_sequence('branch.branch_period_ledgers', 'id'), COALESCE((SELECT MAX(id) FROM branch.branch_period_ledgers), 1), (SELECT EXISTS (SELECT 1 FROM branch.branch_period_ledgers)));
SELECT setval(pg_get_serial_sequence('customer.clients', 'id'), COALESCE((SELECT MAX(id) FROM customer.clients), 1), (SELECT EXISTS (SELECT 1 FROM customer.clients)));
SELECT setval(pg_get_serial_sequence('customer.client_contacts', 'id'), COALESCE((SELECT MAX(id) FROM customer.client_contacts), 1), (SELECT EXISTS (SELECT 1 FROM customer.client_contacts)));
SELECT setval(pg_get_serial_sequence('customer.construction_sites', 'id'), COALESCE((SELECT MAX(id) FROM customer.construction_sites), 1), (SELECT EXISTS (SELECT 1 FROM customer.construction_sites)));
SELECT setval(pg_get_serial_sequence('customer.client_balances_monthly', 'id'), COALESCE((SELECT MAX(id) FROM customer.client_balances_monthly), 1), (SELECT EXISTS (SELECT 1 FROM customer.client_balances_monthly)));
SELECT setval(pg_get_serial_sequence('fleet.equipment_categories', 'id'), COALESCE((SELECT MAX(id) FROM fleet.equipment_categories), 1), (SELECT EXISTS (SELECT 1 FROM fleet.equipment_categories)));
SELECT setval(pg_get_serial_sequence('fleet.equipment_tariffs', 'id'), COALESCE((SELECT MAX(id) FROM fleet.equipment_tariffs), 1), (SELECT EXISTS (SELECT 1 FROM fleet.equipment_tariffs)));
SELECT setval(pg_get_serial_sequence('fleet.equipment_telemetry_daily', 'id'), COALESCE((SELECT MAX(id) FROM fleet.equipment_telemetry_daily), 1), (SELECT EXISTS (SELECT 1 FROM fleet.equipment_telemetry_daily)));
SELECT setval(pg_get_serial_sequence('maintenance.service_schedules', 'id'), COALESCE((SELECT MAX(id) FROM maintenance.service_schedules), 1), (SELECT EXISTS (SELECT 1 FROM maintenance.service_schedules)));
SELECT setval(pg_get_serial_sequence('maintenance.maintenance_logs', 'id'), COALESCE((SELECT MAX(id) FROM maintenance.maintenance_logs), 1), (SELECT EXISTS (SELECT 1 FROM maintenance.maintenance_logs)));
SELECT setval(pg_get_serial_sequence('maintenance.spare_parts_usage', 'id'), COALESCE((SELECT MAX(id) FROM maintenance.spare_parts_usage), 1), (SELECT EXISTS (SELECT 1 FROM maintenance.spare_parts_usage)));
SELECT setval(pg_get_serial_sequence('driver.driver_equipment_bindings', 'id'), COALESCE((SELECT MAX(id) FROM driver.driver_equipment_bindings), 1), (SELECT EXISTS (SELECT 1 FROM driver.driver_equipment_bindings)));
SELECT setval(pg_get_serial_sequence('driver.driver_timesheet_days', 'id'), COALESCE((SELECT MAX(id) FROM driver.driver_timesheet_days), 1), (SELECT EXISTS (SELECT 1 FROM driver.driver_timesheet_days)));
SELECT setval(pg_get_serial_sequence('driver.driver_cards', 'id'), COALESCE((SELECT MAX(id) FROM driver.driver_cards), 1), (SELECT EXISTS (SELECT 1 FROM driver.driver_cards)));
SELECT setval(pg_get_serial_sequence('driver.driver_card_transactions', 'id'), COALESCE((SELECT MAX(id) FROM driver.driver_card_transactions), 1), (SELECT EXISTS (SELECT 1 FROM driver.driver_card_transactions)));
SELECT setval(pg_get_serial_sequence('driver.driver_payroll_monthly', 'id'), COALESCE((SELECT MAX(id) FROM driver.driver_payroll_monthly), 1), (SELECT EXISTS (SELECT 1 FROM driver.driver_payroll_monthly)));
SELECT setval(pg_get_serial_sequence('subrent.private_contractors', 'id'), COALESCE((SELECT MAX(id) FROM subrent.private_contractors), 1), (SELECT EXISTS (SELECT 1 FROM subrent.private_contractors)));
SELECT setval(pg_get_serial_sequence('subrent.subrent_contracts', 'id'), COALESCE((SELECT MAX(id) FROM subrent.subrent_contracts), 1), (SELECT EXISTS (SELECT 1 FROM subrent.subrent_contracts)));
SELECT setval(pg_get_serial_sequence('subrent.subrent_equipment', 'id'), COALESCE((SELECT MAX(id) FROM subrent.subrent_equipment), 1), (SELECT EXISTS (SELECT 1 FROM subrent.subrent_equipment)));
SELECT setval(pg_get_serial_sequence('subrent.subrent_shifts', 'id'), COALESCE((SELECT MAX(id) FROM subrent.subrent_shifts), 1), (SELECT EXISTS (SELECT 1 FROM subrent.subrent_shifts)));
SELECT setval(pg_get_serial_sequence('subrent.subrent_settlements', 'id'), COALESCE((SELECT MAX(id) FROM subrent.subrent_settlements), 1), (SELECT EXISTS (SELECT 1 FROM subrent.subrent_settlements)));
SELECT setval(pg_get_serial_sequence('crm.deal_stage_history', 'id'), COALESCE((SELECT MAX(id) FROM crm.deal_stage_history), 1), (SELECT EXISTS (SELECT 1 FROM crm.deal_stage_history)));
SELECT setval(pg_get_serial_sequence('crm.deal_confirmations', 'id'), COALESCE((SELECT MAX(id) FROM crm.deal_confirmations), 1), (SELECT EXISTS (SELECT 1 FROM crm.deal_confirmations)));
SELECT setval(pg_get_serial_sequence('erp.legal_disputes', 'id'), COALESCE((SELECT MAX(id) FROM erp.legal_disputes), 1), (SELECT EXISTS (SELECT 1 FROM erp.legal_disputes)));
SELECT setval(pg_get_serial_sequence('erp.cost_allocations_monthly', 'id'), COALESCE((SELECT MAX(id) FROM erp.cost_allocations_monthly), 1), (SELECT EXISTS (SELECT 1 FROM erp.cost_allocations_monthly)));
SELECT setval(pg_get_serial_sequence('erp.onec_sync_logs', 'id'), COALESCE((SELECT MAX(id) FROM erp.onec_sync_logs), 1), (SELECT EXISTS (SELECT 1 FROM erp.onec_sync_logs)));
SELECT setval(pg_get_serial_sequence('forms.waybills', 'id'), COALESCE((SELECT MAX(id) FROM forms.waybills), 1), (SELECT EXISTS (SELECT 1 FROM forms.waybills)));
SELECT setval(pg_get_serial_sequence('forms.work_act_items', 'id'), COALESCE((SELECT MAX(id) FROM forms.work_act_items), 1), (SELECT EXISTS (SELECT 1 FROM forms.work_act_items)));
SELECT setval(pg_get_serial_sequence('audit.fuel_audit_logs', 'id'), COALESCE((SELECT MAX(id) FROM audit.fuel_audit_logs), 1), (SELECT EXISTS (SELECT 1 FROM audit.fuel_audit_logs)));
SELECT setval(pg_get_serial_sequence('rag.document_chunks', 'id'), COALESCE((SELECT MAX(id) FROM rag.document_chunks), 1), (SELECT EXISTS (SELECT 1 FROM rag.document_chunks)));
SELECT setval(pg_get_serial_sequence('rag.retrieval_logs', 'id'), COALESCE((SELECT MAX(id) FROM rag.retrieval_logs), 1), (SELECT EXISTS (SELECT 1 FROM rag.retrieval_logs)));
SELECT setval(pg_get_serial_sequence('meta.users', 'id'), COALESCE((SELECT MAX(id) FROM meta.users), 1), (SELECT EXISTS (SELECT 1 FROM meta.users)));

COMMIT;
