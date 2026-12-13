/* [recorte do teste: linhas do fonte omitidas aqui] */
					const uint8_t *value, uint16_t length,
					void *user_data)
{
	uint8_t mute_state;

	memcpy(&mute_state, value, sizeof(mute_state));

	DBG(micp, "Mute state: 0x%x", mute_state);
}
/* [recorte do teste: linhas do fonte omitidas aqui] */
