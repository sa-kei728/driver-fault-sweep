/* Records the I2C transfers of one device, and fails the chosen one. It knows nothing about the device. */

#ifndef I2C_FAULT_H_
#define I2C_FAULT_H_

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/drivers/emul.h>

/* Transfers count from 1, so this fails none. */
#define I2C_FAULT_NONE 0

struct i2c_fault_transfer {
	int number;
	int address;
	bool read;
	/* The first byte that the driver writes, usually the number of a register, or -1 without one. */
	int first_byte;
	/* Bytes without the first one above. */
	uint32_t length;
	int result;
};

typedef void (*i2c_fault_report_t)(const struct i2c_fault_transfer *transfer);

/* From here on, reports each transfer when it is over, and fails the one with this number. */
void i2c_fault_attach(const struct emul *target, int number, i2c_fault_report_t report);

void i2c_fault_detach(const struct emul *target);

#endif /* I2C_FAULT_H_ */
