#include <errno.h>
#include <limits.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

static int parse_number(const char *text, long max) {
  char *end;
  errno = 0;
  long value = strtol(text, &end, 10);
  if (errno || end == text || *end != '\0' || value < 1 || value > max) {
    fprintf(stderr, "Invalid numeric argument: %s\n", text);
    exit(EXIT_FAILURE);
  }
  return (int)value;
}

int main(int argc, char *argv[]) {
  int fd;
  ssize_t nread;
  struct sockaddr_in servaddr;
  if (argc != 4) {
    fprintf(stderr, "Usage: %s <IP> <port> <bufsize>\n", argv[0]);
    exit(1);
  }
  int port = parse_number(argv[2], 65535);
  int bufsize = parse_number(argv[3], INT_MAX - 1);
  char *buf = malloc((size_t)bufsize);
  if (buf == NULL) {
    perror("malloc");
    exit(1);
  }

  if ((fd = socket(AF_INET, SOCK_STREAM, 0)) < 0) {
    perror("socket creating");
    exit(1);
  }

  memset(&servaddr, 0, sizeof(servaddr));
  servaddr.sin_family = AF_INET;

  if (inet_pton(AF_INET, argv[1], &servaddr.sin_addr) != 1) {
    fprintf(stderr, "bad address\n");
    exit(1);
  }

  servaddr.sin_port = htons(port);

  if (connect(fd, (struct sockaddr *)&servaddr, sizeof(servaddr)) < 0) {
    perror("connect");
    exit(1);
  }

  write(1, "Input message to send\n", 22);
  while ((nread = read(0, buf, bufsize)) > 0) {
    ssize_t sent = 0;
    while (sent < nread) {
      ssize_t n = write(fd, buf + sent, (size_t)(nread - sent));
      if (n < 0 && errno == EINTR) continue;
      if (n <= 0) {
        perror("write");
        exit(1);
      }
      sent += n;
    }
  }
  if (nread < 0) {
    perror("read");
    exit(1);
  }

  close(fd);
  free(buf);
  exit(0);
}
