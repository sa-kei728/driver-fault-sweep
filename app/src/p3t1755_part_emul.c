/*
 * The functions of the handwritten emulator of Zephyr for the P3T1755, for the emulator from its definition. The
 * handwritten tests of Zephyr and p3t1755.c run with either of them. Those of p3t1755_timing.h are only for p3t1755.c.
 */

#include "p3t1755.h"
#include "p3t1755_emul.h"
#include "p3t1755_timing.h"
#include "part_emul.h"

void p3t1755_emul_reset(const struct emul *target)
{
	part_emul_reset(target);
}

void p3t1755_emul_set_temperature(const struct emul *target, int16_t sample)
{
	part_emul_set_outside(target, sample);
}

void p3t1755_leave_temperature(const struct emul *target, int16_t sample)
{
	part_emul_leave_value(target, sample);
}

void p3t1755_get_conversion(const struct emul *target, struct conversion *conversion)
{
	part_emul_get_conversion(target, conversion);
}

uint8_t p3t1755_emul_get_config(const struct emul *target)
{
	return part_emul_get_register(target, P3T1755_CONFIG_REG);
}

void p3t1755_emul_set_config(const struct emul *target, uint8_t config)
{
	part_emul_set_register(target, P3T1755_CONFIG_REG, config);
}

uint32_t p3t1755_emul_get_config_write_count(const struct emul *target)
{
	const struct part_emul_data *data = target->data;

	return data->write_count;
}

void p3t1755_emul_set_read_failure(const struct emul *target, bool fail)
{
	struct part_emul_data *data = target->data;

	data->fail_reads = fail;
}

void p3t1755_emul_set_write_failure(const struct emul *target, bool fail)
{
	struct part_emul_data *data = target->data;

	data->fail_writes = fail;
}
