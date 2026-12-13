/* [recorte do teste: linhas do fonte omitidas aqui] */
	int ref_count;
	unsigned int id;
	unsigned int att_id;
	void *data;
	void (*destroy)(void *);
};
/* [recorte do teste: linhas do fonte omitidas aqui] */
	if (!success)
		goto done;

	DBG(client, "Ext. prop value: 0x%04x", (uint16_t)value[0]);

	desc_attr = queue_pop_head(op->ext_prop_desc);
	if (!desc_attr)
/* [recorte do teste: linhas do fonte omitidas aqui] */
						struct bt_gatt_result *result,
						void *user_data)
{
	struct discovery_op *op = user_data;
	struct bt_gatt_client *client = op->client;
	const uint8_t *hash = NULL, *value;
	uint16_t len, handle;
	struct bt_gatt_iter iter;

	if (!success)
		goto discover;

	bt_gatt_iter_init(&iter, result);
	bt_gatt_iter_next_read_by_type(&iter, &handle, &len, &value);

	DBG(client, "DB Hash found: handle 0x%04x length 0x%04x",
							handle, len);
/* [recorte do teste: linhas do fonte omitidas aqui] */
static bool read_db_hash(struct discovery_op *op)
{
	struct bt_gatt_client *client = op->client;
	bt_uuid_t uuid;

	/* Check if hash was already been read or there are more services to
/* [recorte do teste: linhas do fonte omitidas aqui] */
	if (!op->hash)
		return false;

	if (!bt_gatt_read_by_type(client->att, 0x0001, 0xffff, &uuid,
							db_hash_read_cb,
							discovery_op_ref(op),
							discovery_op_unref)) {
		discovery_op_unref(op);
		return false;
	}

/* [recorte do teste: linhas do fonte omitidas aqui] */
static void db_server_feat_read(bool success, uint8_t att_ecode,
				struct bt_gatt_result *result, void *user_data)
{
	struct discovery_op *op = user_data;
	struct bt_gatt_client *client = op->client;
	const uint8_t *value;
	uint16_t len, handle;
	struct bt_gatt_iter iter;

	if (!result)
		return;

	bt_gatt_iter_init(&iter, result);
	bt_gatt_iter_next_read_by_type(&iter, &handle, &len, &value);

	DBG(client, "Server Features found: handle 0x%04x "
				"length 0x%04x value 0x%02x", handle, len,
/* [recorte do teste: linhas do fonte omitidas aqui] */
static void read_server_feat(struct discovery_op *op)
{
	struct bt_gatt_client *client = op->client;
	struct gatt_db_attribute *attr = NULL;
	const uint8_t *feat = NULL;
	bt_uuid_t uuid;
/* [recorte do teste: linhas do fonte omitidas aqui] */
			return;
	}

	if (!bt_gatt_read_by_type(client->att, 0x0001, 0xffff, &uuid,
							db_server_feat_read,
							discovery_op_ref(op),
							discovery_op_unref))
		discovery_op_unref(op);
}

static void exchange_mtu_cb(bool success, uint8_t att_ecode, void *user_data)
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct bt_gatt_client *client = user_data;
	struct service_changed_op *op;
	uint16_t start, end;

	if (length != 4)
		return;

	start = get_le16(value);
	end = get_le16(value + 2);

	if (start > end) {
		DBG(client,
			"Service Changed received with invalid handles");
/* [recorte do teste: linhas do fonte omitidas aqui] */
					void *user_data)
{
	struct bt_gatt_client *client = user_data;
	struct value_data data;

	bt_gatt_client_ref(client);
/* [recorte do teste: linhas do fonte omitidas aqui] */
	memset(&data, 0, sizeof(data));

	if (opcode == BT_ATT_OP_HANDLE_NFY_MULT) {
		while (length >= 4) {
			data.handle = get_le16(pdu);
			length -= 2;
			pdu += 2;

			data.len = get_le16(pdu);
			length -= 2;
			pdu += 2;

			if (data.len > length)
				data.len = length;

			data.data = pdu;

			queue_foreach(client->notify_list, notify_handler,
								&data);

			length -= data.len;
			pdu += data.len;
		}
	} else {
		data.handle = get_le16(pdu);
		length -= 2;
		pdu += 2;

		data.len = length;
		data.data = pdu;

		queue_foreach(client->notify_list, notify_handler, &data);
	}
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	req->removed = true;

	if (req->long_write)
		return cancel_long_write_req(req->client, req);

/* [recorte do teste: linhas do fonte omitidas aqui] */
	struct read_op *op = req->data;
	uint8_t att_ecode;
	bool success;

	if ((opcode != BT_ATT_OP_READ_MULT_RSP &&
			opcode != BT_ATT_OP_READ_MULT_VL_RSP) ||
/* [recorte do teste: linhas do fonte omitidas aqui] */
		return;
	}

	/* Parse response */
	while (length >= 2) {
		uint16_t len;

		len = get_le16(pdu);
		length -= 2;
		pdu += 2;

		/* The Length Value Tuple List may be truncated within the
		 * first two octets of a tuple due to the size limits of the
		 * current ATT_MTU.
		 */
		if (len > length)
			length = len;

		op->callback(success, att_ecode, pdu, len, op->user_data);
	}
}

unsigned int bt_gatt_client_read_multiple(struct bt_gatt_client *client,
/* [recorte do teste: linhas do fonte omitidas aqui] */
					bt_gatt_client_destroy_func_t destroy)
{
	uint8_t *pdu = newa(uint8_t, num_handles * 2);
	struct request *req;
	struct read_op *op;
	uint8_t opcode;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	req->destroy = destroy_read_op;

	for (i = 0; i < num_handles; i++)
		put_le16(handles[i], pdu + (2 * i));

	opcode = bt_gatt_client_get_features(client) &
		BT_GATT_CHRC_CLI_FEAT_EATT ? BT_ATT_OP_READ_MULT_VL_REQ :
		BT_ATT_OP_READ_MULT_REQ;

	req->att_id = bt_att_send(client->att, opcode, pdu, num_handles * 2,
							read_multiple_cb, req,
							request_unref);
	if (!req->att_id) {
/* [recorte do teste: linhas do fonte omitidas aqui] */
static bool append_chunk(struct read_long_op *op, const uint8_t *data,
								uint16_t len)
{
	void *buf;

	/* Truncate if the data would exceed maximum length */
	if (op->offset + len > BT_ATT_MAX_VALUE_LEN)
		len = BT_ATT_MAX_VALUE_LEN - op->offset;

	buf = realloc(op->iov.iov_base, op->iov.iov_len + len);
	if (!buf)
		return false;

	op->iov.iov_base = buf;

	memcpy(op->iov.iov_base + op->iov.iov_len, data, len);

	op->iov.iov_len += len;
	op->offset += len;

	return true;
/* [recorte do teste: linhas do fonte omitidas aqui] */

	if (length >= bt_att_get_mtu(op->client->att) - 1) {
		uint8_t pdu[4];
		int err;

		put_le16(op->value_handle, pdu);
		put_le16(op->offset, pdu + 2);

		err = bt_att_resend(op->client->att, req->att_id,
							BT_ATT_OP_READ_BLOB_REQ,
							pdu, sizeof(pdu),
							read_long_cb,
							request_ref(req),
							request_unref);
/* [recorte do teste: linhas do fonte omitidas aqui] */
	struct read_long_op *op;
	uint8_t att_op;
	uint8_t pdu[4];
	uint16_t pdu_len;

	if (!client)
		return 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	req->data = op;
	req->destroy = destroy_read_long_op;

	put_le16(value_handle, pdu);
	pdu_len = sizeof(value_handle);

	/*
	 * Core v4.2, part F, section 1.3.4.4.5:
/* [recorte do teste: linhas do fonte omitidas aqui] */

	if (op->offset) {
		att_op = BT_ATT_OP_READ_BLOB_REQ;
		pdu_len += sizeof(op->offset);

		put_le16(op->offset, pdu + 2);
	} else {
		att_op = BT_ATT_OP_READ_REQ;
	}

	req->att_id = bt_att_send(client->att, att_op, pdu, pdu_len,
					read_long_cb, req, request_unref);

	if (!req->att_id) {
		op->destroy = NULL;
/* [recorte do teste: linhas do fonte omitidas aqui] */
					bool signed_write,
					const uint8_t *value, uint16_t length) {
	uint8_t *pdu = newa(uint8_t, 2 + length);
	struct request *req;
	int security;
	uint8_t op;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	} else
		op = BT_ATT_OP_WRITE_CMD;

	put_le16(value_handle, pdu);
	memcpy(pdu + 2, value, length);

	req->att_id = bt_att_send(client->att, op, pdu, 2 + length, NULL, req,
								request_unref);
	if (!req->att_id) {
		request_unref(req);
		return 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	struct request *req;
	struct write_op *op;
	uint8_t *pdu = newa(uint8_t, 2 + length);

	if (!client)
		return 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	req->data = op;
	req->destroy = destroy_write_op;

	put_le16(value_handle, pdu);
	memcpy(pdu + 2, value, length);

	req->att_id = bt_att_send(client->att, BT_ATT_OP_WRITE_REQ,
							pdu, 2 + length,
							write_cb, req,
							request_unref);
	if (!req->att_id) {
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct long_write_op *op = req->data;
	bool success = true;
	uint8_t *pdu;
	int err;

	pdu = malloc(op->cur_length + 4);
	if (!pdu) {
		success = false;
		goto done;
	}

	put_le16(op->value_handle, pdu);
	put_le16(op->offset + op->index, pdu + 2);
	memcpy(pdu + 4, op->value + op->index, op->cur_length);

	err = bt_att_resend(op->client->att, req->att_id,
						BT_ATT_OP_PREP_WRITE_REQ,
						pdu, op->cur_length + 4,
						prepare_write_cb,
						request_ref(req),
						request_unref);
/* [recorte do teste: linhas do fonte omitidas aqui] */
		success = false;
	}

	free(pdu);

	/* If so far successful, then the operation should continue.
	 * Otherwise, there was an error and the procedure should be
/* [recorte do teste: linhas do fonte omitidas aqui] */
	}

	if (op->reliable) {
		if (!pdu || length != (op->cur_length + 4)) {
			success = false;
			reliable_error = true;
			goto done;
		}

		if (get_le16(pdu) != op->value_handle ||
				get_le16(pdu + 2) != (op->offset + op->index)) {
			success = false;
			reliable_error = true;
			goto done;
		}

		if (memcmp(pdu + 4, op->value + op->index, op->cur_length)) {
			success = false;
			reliable_error = true;
			goto done;
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct request *req;
	struct long_write_op *op;
	uint8_t *pdu;

	if (!client)
		return 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
		return req->id;
	}

	pdu = malloc(op->cur_length + 4);
	if (!pdu) {
		free(op->value);
		free(op);
		return 0;
	}

	put_le16(value_handle, pdu);
	put_le16(offset, pdu + 2);
	memcpy(pdu + 4, op->value, op->cur_length);

	req->att_id = bt_att_send(client->att, BT_ATT_OP_PREP_WRITE_REQ,
							pdu, op->cur_length + 4,
							prepare_write_cb, req,
							request_unref);
	free(pdu);

	if (!req->att_id) {
		op->destroy = NULL;
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct request *req = user_data;
	struct prep_write_op *op = req->data;
	bool success;
	uint8_t att_ecode;
	bool reliable_error;
/* [recorte do teste: linhas do fonte omitidas aqui] */
		goto done;
	}

	if (!pdu || length != op->pdu_len ||
					memcmp(pdu, op->pdu, op->pdu_len)) {
		success = false;
		reliable_error = true;
		att_ecode = 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	struct request *req;
	struct prep_write_op *op;
	uint8_t *pdu = newa(uint8_t, 4 + length);

	if (!client)
		return 0;
/* [recorte do teste: linhas do fonte omitidas aqui] */
	req->destroy = destroy_prep_write_op;
	req->prep_write = true;

	put_le16(value_handle, pdu);
	put_le16(offset, pdu + 2);
	memcpy(pdu + 4, value, length);

	/*
	 * Before sending command we need to remember pdu as we need to validate
	 * it in the response. Store handle, offset and value. Therefore
	 * increase length by 4 (handle + offset) as we need it in couple places
	 * below
	 */
	length += 4;

	op->pdu = malloc(length);
	if (!op->pdu) {
		op->destroy = NULL;
		request_unref(req);
		return 0;
	}

	memcpy(op->pdu, pdu, length);
	op->pdu_len = length;

	/*
	 * Now we are ready to send command
	 * Note that request_unref will be done on write execute
	 */
	req->att_id = bt_att_send(client->att, BT_ATT_OP_PREP_WRITE_REQ, pdu,
					length, prep_write_cb, req,
					NULL);
	if (!req->att_id) {
		op->destroy = NULL;
		request_unref(req);
/* [recorte do teste: linhas do fonte omitidas aqui] */
