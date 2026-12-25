// SPDX-License-Identifier: GPL-2.0-only
/*
 * mtd_write_strict_g7615av5: erase + write + per-block readback verify of a
 * file into a raw NAND MTD region on stock ZTE ZXHN G7615AV5 firmware whose
 * BusyBox lacks nandwrite/flash_erase.
 *
 *   mtd_write_strict_g7615av5 <mtd_dev> <hex_offset> <hex_limit_len> <file>
 *
 * Safety invariants:
 *  - On 128 KiB PEB stock NAND, requires either:
 *      * /proc/capability/flashtype containing "HYF2GQ4UAACAE" (256 B OOB), or
 *      * /proc/capability/flashid matching Winbond "ef,aa,22".
 *    Explicitly refuses HYF2GQ4UTACAE (128 B OOB read-only) and unknown dies.
 *  - On /dev/mtd1 ("u-boot", 0x300000, PEB 0x20000), ONLY offset 0x280000 with
 *    limit 0x20000 (the single 128 KiB U-Boot env block) is writable, and a bad
 *    block there aborts immediately.
 *  - Bad blocks in kernel slots are skipped (matching U-Boot `nand read`), and
 *    every written block is read back and memcmp()-verified before advancing.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <mtd/mtd-user.h>

static int all_ff(const unsigned char *p, size_t n)
{
	for (size_t i = 0; i < n; i++)
		if (p[i] != 0xff)
			return 0;
	return 1;
}

static int g7615av5_nand_writable(unsigned int erasesize, unsigned int oobsize)
{
	char line[256];
	FILE *fp;
	int ok = 0;

	if (erasesize != 0x20000)
		return 0;

	/* First check /proc/capability/flashtype for explicit allow/deny. */
	fp = fopen("/proc/capability/flashtype", "r");
	if (fp) {
		while (fgets(line, sizeof(line), fp)) {
			if (strstr(line, "HYF2GQ4UTACAE") != NULL) {
				fclose(fp);
				return 0;
			}
			if (strstr(line, "HYF2GQ4UAACAE") != NULL && oobsize == 256)
				ok = 1;
		}
		fclose(fp);
		if (ok)
			return 1;
	}

	/* Fallback: Winbond W25N02GV (ef,aa,22) with 128 B OOB. */
	fp = fopen("/proc/capability/flashid", "r");
	if (fp) {
		unsigned int vendor = 0, dev = 0, ext = 0;
		int end = 0;
		if (fgets(line, sizeof(line), fp) &&
		    sscanf(line, "flashid: %2x,%2x,%2x%n", &vendor, &dev, &ext, &end) == 3 &&
		    (line[end] == ',' || line[end] == '\n' || line[end] == '\r' || !line[end]) &&
		    vendor == 0xef && dev == 0xaa && ext == 0x22)
			ok = 1;
		fclose(fp);
	}
	return ok;
}

int main(int argc, char **argv)
{
	if (argc != 5) {
		fprintf(stderr, "usage: %s <mtd_dev> <hex_offset> <hex_limit_len> <file>\n", argv[0]);
		return 2;
	}
	const char *dev = argv[1];
	const char *path = argv[4];
	char *e1 = NULL, *e2 = NULL;
	unsigned long long off = strtoull(argv[2], &e1, 0);
	unsigned long long lim = strtoull(argv[3], &e2, 0);
	if (!e1 || *e1 || !e2 || *e2 || lim == 0) {
		fprintf(stderr, "invalid offset/limit\n");
		return 2;
	}

	int in = open(path, O_RDONLY);
	if (in < 0) {
		perror("open input");
		return 1;
	}
	struct stat st;
	if (fstat(in, &st) != 0 || st.st_size <= 0) {
		fprintf(stderr, "input empty or unreadable\n");
		close(in);
		return 2;
	}
	unsigned long long fsz = (unsigned long long)st.st_size;

	int fd = open(dev, O_RDWR | O_SYNC);
	if (fd < 0) {
		perror("open mtd");
		close(in);
		return 1;
	}
	struct mtd_info_user info;
	if (ioctl(fd, MEMGETINFO, &info) != 0) {
		perror("MEMGETINFO");
		close(fd);
		close(in);
		return 1;
	}
	if (info.type != MTD_NANDFLASH && info.type != MTD_MLCNANDFLASH) {
		fprintf(stderr, "refusing: %s is not NAND (type=%u)\n", dev, info.type);
		close(fd);
		close(in);
		return 2;
	}
	if (!g7615av5_nand_writable(info.erasesize, info.oobsize)) {
		fprintf(stderr,
			"REFUSED: unsupported/read-only 128 KiB SPI-NAND (erasesize=0x%x oobsize=%u; require HYF2GQ4UAACAE/256 or Winbond ef,aa,22)\n",
			info.erasesize, info.oobsize);
		close(fd);
		close(in);
		return 2;
	}

	const unsigned long long ebs = info.erasesize;
	int is_env = 0;
	if (strcmp(dev, "/dev/mtd1") == 0) {
		is_env = (info.size == 0x300000U && ebs == 0x20000ULL &&
			  off == 0x280000ULL && lim == 0x20000ULL);
		if (!is_env) {
			fprintf(stderr,
				"REFUSED: /dev/mtd1 only allows off=0x280000 lim=0x20000 (got off=0x%llx lim=0x%llx size=0x%x)\n",
				off, lim, info.size);
			close(fd);
			close(in);
			return 3;
		}
	}
	if (ebs == 0 || (off % ebs) != 0 || (lim % ebs) != 0) {
		fprintf(stderr, "unaligned off=0x%llx limit=0x%llx erasesize=0x%llx\n", off, lim, ebs);
		close(fd);
		close(in);
		return 2;
	}
	if (off + lim > info.size) {
		fprintf(stderr, "out of range: off+limit=0x%llx > mtd.size=0x%x\n", off + lim, info.size);
		close(fd);
		close(in);
		return 2;
	}
	if (fsz > lim) {
		fprintf(stderr, "file (0x%llx B) larger than limit (0x%llx B)\n", fsz, lim);
		close(fd);
		close(in);
		return 2;
	}

	unsigned char *buf = malloc(ebs), *rb = malloc(ebs);
	if (!buf || !rb) {
		fprintf(stderr, "oom\n");
		free(buf);
		free(rb);
		close(fd);
		close(in);
		return 1;
	}

	unsigned long long done = 0, cur = off, skipped = 0;
	while (done < fsz) {
		if (cur + ebs > off + lim) {
			fprintf(stderr, "ran out of good blocks inside limit (written 0x%llx of 0x%llx)\n", done, fsz);
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}
		loff_t pos = (loff_t)cur;
		int bad = ioctl(fd, MEMGETBADBLOCK, &pos);
		if (bad < 0) {
			perror("MEMGETBADBLOCK");
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}
		if (bad > 0) {
			if (is_env) {
				fprintf(stderr, "env block 0x%llx is BAD; aborting\n", cur);
				free(buf);
				free(rb);
				close(fd);
				close(in);
				return 1;
			}
			fprintf(stderr, "skip bad block at 0x%llx\n", cur);
			skipped++;
			cur += ebs;
			continue;
		}

		size_t want = (fsz - done) < ebs ? (size_t)(fsz - done) : (size_t)ebs;
		memset(buf, 0xff, ebs);
		if (pread(in, buf, want, (off_t)done) != (ssize_t)want) {
			perror("read input");
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}

		struct erase_info_user ei = { .start = (uint32_t)cur, .length = (uint32_t)ebs };
		if (ioctl(fd, MEMERASE, &ei) != 0) {
			fprintf(stderr, "MEMERASE failed at 0x%llx: %s\n", cur, strerror(errno));
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}

		for (unsigned long long p = 0; p < ebs; p += info.writesize) {
			if (all_ff(buf + p, info.writesize))
				continue;
			if (pwrite(fd, buf + p, info.writesize, (off_t)(cur + p)) != (ssize_t)info.writesize) {
				fprintf(stderr, "write failed at 0x%llx: %s\n", cur + p, strerror(errno));
				free(buf);
				free(rb);
				close(fd);
				close(in);
				return 1;
			}
		}

		if (pread(fd, rb, ebs, (off_t)cur) != (ssize_t)ebs) {
			fprintf(stderr, "readback failed at 0x%llx: %s\n", cur, strerror(errno));
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}
		if (memcmp(buf, rb, ebs) != 0) {
			fprintf(stderr, "VERIFY MISMATCH at block 0x%llx\n", cur);
			free(buf);
			free(rb);
			close(fd);
			close(in);
			return 1;
		}

		done += want;
		cur += ebs;
	}

	free(buf);
	free(rb);
	close(fd);
	close(in);
	printf("OK: dev=%s off=0x%llx bytes=0x%llx end=0x%llx skipped_bad=%llu verified\n",
	       dev, off, fsz, cur, skipped);
	return 0;
}
