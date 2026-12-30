/* What all memories have in common. Only the interface of the driver and the way to the emulator differ. */

#ifndef MEMORY_H_
#define MEMORY_H_

#include <stddef.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/sys/util.h>

#include "scenario.h"

/*
 * Three contents of a memory. Each byte depends on its offset, and differs between the three. Otherwise nobody could
 * see whether a byte is old, new, or at the wrong place.
 */
#define FIRST_BYTE(offset)  ((uint8_t)~SECOND_BYTE(offset))
#define SECOND_BYTE(offset) ((uint8_t)((offset) ^ 0x5a))
#define THIRD_BYTE(offset)  ((uint8_t)((offset) ^ 0x55))

/* The bytes of a range with such a content. The length has to be a number, and not an expression. */
#define MEMORY_BYTES(_content, _offset, _length) {LISTIFY(_length, MEMORY_BYTE, (,), _content, _offset)}
#define MEMORY_BYTE(_index, _content, _offset)   _content(_offset + _index)

struct memory {
	size_t size;
	/* Through the driver, as an application does. */
	int (*write)(const struct device *dev, size_t offset, size_t length, const uint8_t *bytes);
	int (*read)(const struct device *dev, size_t offset, size_t length, uint8_t *bytes);
	/* Through the emulator, and not through the bus. */
	int (*set)(const struct emul *emul, size_t offset, size_t length, const uint8_t *bytes);
};

/* Fills the memory with the first or the second content, and checks that the driver can read it. */
int memory_prepare_write(const struct emul *emul, const struct memory *memory);
int memory_prepare_read(const struct emul *emul, const struct memory *memory);

/* Writes the third content to the range, and reads it back into the bytes. */
int memory_check(const struct emul *emul, const struct memory *memory, const struct area *range, uint8_t *bytes);

/* Gives the content to write, after each byte of the range in the device has been made different from it. */
int memory_prepare_range(const struct emul *emul, const struct memory *memory, const struct area *range,
			 uint8_t *bytes);

/* Writes the bytes to the range, and reads them back. Gives the first error, or 0. */
int memory_write_and_read(const struct emul *emul, const struct memory *memory, const struct area *range,
			  uint8_t *bytes);

#endif /* MEMORY_H_ */
