/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct report *report = user_data;
	struct bt_hog *hog = report->hog;

	if (!success)
		DBG(hog, "Error reading CCC value: 0x%02x", att_ecode);
	else if (length == 2)
		DBG(hog, "Report 0x%04x: CCC 0x%04x",
				report->value_handle, get_le16(value));

	/* Enable notifications regardless, as the HID Device may not
	 * persist them.
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct report *report = user_data;
	struct bt_hog *hog = report->hog;

	if (!success) {
		DBG(hog, "Read Report Reference descriptor failed: 0x%02x",
/* [recorte do teste: linhas do fonte omitidas aqui] */

	cache_value(hog, report->ref_handle, value, length);

	report->id = value[0];
	report->type = value[1];

	DBG(hog, "Report 0x%04x: id 0x%02x type %s", report->value_handle,
				report->id, type_to_string(report->type));
/* [recorte do teste: linhas do fonte omitidas aqui] */
{
	struct ext_ref *ref = user_data;
	struct bt_hog *hog = ref->hog;
	uint16_t uuid16;

	if (!success) {
/* [recorte do teste: linhas do fonte omitidas aqui] */

	cache_value(hog, ref->handle, value, length);

	uuid16 = get_le16(value);
	DBG(hog, "External report reference read, external report "
				"characteristic UUID: 0x%04x", uuid16);

/* [recorte do teste: linhas do fonte omitidas aqui] */
					void *user_data)
{
	struct bt_hog *hog = user_data;

	if (!success) {
		DBG(hog, "HID SCI Mode read failed: 0x%02x", att_ecode);
		return;
	}

	if (length != 1) {
		DBG(hog, "Malformed HID SCI Mode: length %u", length);
		return;
	}

	hog->sci_mode = value[0];

	DBG(hog, "SCI Mode: 0x%02X", value[0]);

}

/* [recorte do teste: linhas do fonte omitidas aqui] */
					void *user_data)
{
	struct bt_hog *hog = user_data;
	uint8_t min_conn_interval;
	uint8_t num_grps;
	uint8_t i;
/* [recorte do teste: linhas do fonte omitidas aqui] */
		return;
	}

	if (length < 2) {
		DBG(hog, "Malformed HID SCI Information: length %u", length);
		return;
	}

	min_conn_interval = value[0];
	num_grps = value[1];

	DBG(hog, "SCI Info: Minimum Supported Connection Interval: %.3f ms "
		"(0x%02x) Number of Supported Subgroups: %d",
		min_conn_interval * 0.125, min_conn_interval, num_grps);

	for (i = 0; i < num_grps && (2 + i * 6 + 5) < length; i++) {
		uint16_t min, max, stride;
		size_t off = 2 + i * 6;

		min = get_le16(&value[off]);
		max = get_le16(&value[off + 2]);
		stride = get_le16(&value[off + 4]);

		DBG(hog, "  Subgroup[%u]: Min %.3f ms Max %.3f ms "
				"Stride %.3f ms", i, min * 0.125, max * 0.125,
/* [recorte do teste: linhas do fonte omitidas aqui] */
					uint16_t length, void *user_data)
{
	struct bt_hog *hog = user_data;

	if (length != 1) {
		DBG(hog, "Malformed HID SCI Mode notification: length %u",
								length);
		return;
	}

	hog->sci_mode = value[0];

	DBG(hog, "SCI Mode changed: 0x%02X", hog->sci_mode);

	if (hog->sci_mode_func)
/* [recorte do teste: linhas do fonte omitidas aqui] */
					void *user_data)
{
	struct bt_hog *hog = user_data;

	if (!success) {
		DBG(hog, "HID Information read failed: 0x%02x", att_ecode);
/* [recorte do teste: linhas do fonte omitidas aqui] */

	cache_value(hog, hog->info_handle, value, length);

	hog->bcdhid = get_le16(&value[0]);
	hog->bcountrycode = value[2];
	hog->flags = value[3];

	DBG(hog, "bcdHID: 0x%04X bCountryCode: 0x%02X Flags: 0x%02X",
			hog->bcdhid, hog->bcountrycode, hog->flags);
/* [recorte do teste: linhas do fonte omitidas aqui] */
					void *user_data)
{
	struct bt_hog *hog = user_data;

	if (!success) {
		DBG(hog, "Protocol Mode characteristic read failed: 0x%02x",
/* [recorte do teste: linhas do fonte omitidas aqui] */
		return;
	}

	if (length < 1) {
		DBG(hog, "Malformed Protocol Mode: length %u", length);
		return;
	}

	if (value[0] == HOG_PROTO_MODE_BOOT) {
		uint8_t nval = HOG_PROTO_MODE_REPORT;

		DBG(hog, "HoG is operating in Boot Protocol Mode");
/* [recorte do teste: linhas do fonte omitidas aqui] */
		bt_gatt_client_write_without_response(hog->client,
						hog->proto_mode_handle, false,
						&nval, sizeof(nval));
	} else if (value[0] == HOG_PROTO_MODE_REPORT)
		DBG(hog, "HoG is operating in Report Protocol Mode");

}
/* [recorte do teste: linhas do fonte omitidas aqui] */
