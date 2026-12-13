/* [recorte do teste: linhas do fonte omitidas aqui] */
enum context_type {
	ATT,
	CLIENT,
	SERVER
};

/* [recorte do teste: linhas do fonte omitidas aqui] */
		MTU_EXCHANGE_CLIENT_PDUS,				\
		READ_SERVER_FEAT_PDUS

#define SERVICE_DATA_1_PDUS						\
		CLIENT_INIT_PDUS,					\
		raw_pdu(0x10, 0x01, 0x00, 0xff, 0xff, 0x00, 0x28),	\
/* [recorte do teste: linhas do fonte omitidas aqui] */
	uint8_t expected_att_ecode;
	const uint8_t *value;
	uint16_t length;
};

static void destroy_context(struct context *context)
/* [recorte do teste: linhas do fonte omitidas aqui] */
static void client_ready_cb(bool success, uint8_t att_ecode, void *user_data)
{
	struct context *context = user_data;

	g_assert(success);

	if (!context->data->source_db) {
		context_quit(context);
		return;
	}
/* [recorte do teste: linhas do fonte omitidas aqui] */
	g_assert(context->client);
	g_assert(context->client_db);

	gatt_db_foreach_service(context->client_db, NULL, match_services,
						context->data->source_db);

	if (context->data->step) {
		const struct test_step *step = context->data->step;
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct context *context = g_new0(struct context, 1);
	const struct test_data *test_data = data;
	GIOChannel *channel;
	int err, sv[2];

/* [recorte do teste: linhas do fonte omitidas aqui] */
						"bt_gatt_server:", NULL);
		break;
	case CLIENT:
		context->client_db = gatt_db_new();
		g_assert(context->client_db);

		context->client = bt_gatt_client_new(context->client_db,
							context->att, mtu, 0);
		g_assert(context->client);

		bt_gatt_client_set_debug(context->client, print_debug,
/* [recorte do teste: linhas do fonte omitidas aqui] */
	return make_db(specs);
}

static void test_client(gconstpointer data)
{
	create_context(512, data);
}

static void test_server(gconstpointer data)
{
	struct context *context = create_context(512, data);
	ssize_t len;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	tester_monitor('<', 0x0004, 0x0000, pdu.data, len);

	g_free(pdu.data);
}

static void test_search_primary(gconstpointer data)
{
	struct context *context = create_context(512, data);
/* [recorte do teste: linhas do fonte omitidas aqui] */
	.expected_att_ecode = 0x0c,
};

static void multiple_read_cb(bool success, uint8_t att_ecode,
					const uint8_t *value, uint16_t length,
					void *user_data)
/* [recorte do teste: linhas do fonte omitidas aqui] */
	.expected_att_ecode = 0x0c
};

static void read_by_type_cb(bool success, uint8_t att_ecode,
						struct bt_gatt_result *result,
						void *user_data)
/* [recorte do teste: linhas do fonte omitidas aqui] */
	struct bt_gatt_iter iter;

	g_assert(att_ecode == step->expected_att_ecode);

	if (success) {
		uint16_t length, handle;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	.length = 0x03,
};

static void test_server_notification(struct context *context)
{
	const struct test_step *step = context->data->step;
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct gatt_db *service_db_1, *service_db_2, *service_db_3;
	struct gatt_db *ts_small_db, *ts_large_db_1, *ts_tail_db;

	tester_init(&argc, &argv);

	service_db_1 = make_service_data_1_db();
	service_db_2 = make_service_data_2_db();
	service_db_3 = make_service_data_3_db();
/* [recorte do teste: linhas do fonte omitidas aqui] */
	 * Server Configuration.
	 */

	define_test_client("/TP/GAC/CL/BV-01-C", test_client, NULL, NULL,
						raw_pdu(0x02, 0x00, 0x02));

/* [recorte do teste: linhas do fonte omitidas aqui] */
			raw_pdu(0x08, 0x01, 0x00, 0xff, 0xff, 0x0d, 0x2a),
			raw_pdu(0x01, 0x08, 0x0b, 0x00, 0x0c));

	define_test_server("/TP/GAR/SR/BV-03-C/small", test_server, ts_small_db,
			NULL,
			raw_pdu(0x03, 0x00, 0x02),
/* [recorte do teste: linhas do fonte omitidas aqui] */
			raw_pdu(0x0e, 0x03, 0x00, 0x07, 0x00),
			raw_pdu(0x0f, 0x01, 0x02, 0x03));

	define_test_client("/TP/GAR/CL/BI-22-C", test_client, service_db_1,
			&test_multiple_read_6,
			SERVICE_DATA_1_PDUS,
/* [recorte do teste: linhas do fonte omitidas aqui] */
			raw_pdu(0x0e, 0x15, 0xF0, 0x03, 0x00),
			raw_pdu(0x0f, 0x09, 'B', 'l', 'u', 'e', 'Z'));

	define_test_server("/TP/GAR/SR/BV-05-C/large-1", test_server,
			ts_large_db_1, NULL,
			raw_pdu(0x03, 0x00, 0x02),
/* [recorte do teste: linhas do fonte omitidas aqui] */
			raw_pdu(),
			raw_pdu(0x1B, 0x03, 0x00, 0x01, 0x02, 0x03));

	define_test_server("/TP/GAN/SR/BV-01-C", test_server, ts_small_db,
			&test_notification_server_1,
			raw_pdu(0x03, 0x00, 0x02),
/* [recorte do teste: linhas do fonte omitidas aqui] */
			raw_pdu(0xff, 0x00),
			raw_pdu());

	define_test_server("/robustness/hash-db",
			test_hash_db, ts_tail_db, NULL,
			{});
/* [recorte do teste: linhas do fonte omitidas aqui] */
