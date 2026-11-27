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
  const socklen_t kSize = sizeof(struct sockaddr_in);
  int lfd, cfd;
  ssize_t nread;
  struct sockaddr_in servaddr;
  struct sockaddr_in cliaddr;

  if (argc != 3) {
    fprintf(stderr, "Usage: %s <port> <bufsize>\n", argv[0]);
    exit(1);
  }
  int port = parse_number(argv[1], 65535);
  int bufsize = parse_number(argv[2], INT_MAX - 1);
  char *buf = malloc((size_t)bufsize);
  if (buf == NULL) {
    perror("malloc");
    exit(1);
  }

  if ((lfd = socket(AF_INET, SOCK_STREAM, 0)) < 0) {
    perror("socket");
    exit(1);
  }

  memset(&servaddr, 0, kSize);
  servaddr.sin_family = AF_INET;
  servaddr.sin_addr.s_addr = htonl(INADDR_ANY);
  servaddr.sin_port = htons(port);

  if (bind(lfd, (struct sockaddr *)&servaddr, kSize) < 0) {
    perror("bind");
    exit(1);
  }

  if (listen(lfd, 5) < 0) {
    perror("listen");
    exit(1);
  }

  while (1) {
    socklen_t clilen = kSize;

    if ((cfd = accept(lfd, (struct sockaddr *)&cliaddr, &clilen)) < 0) {
      perror("accept");
      exit(1);
    }
    printf("connection established\n");
    fflush(stdout);

    while ((nread = read(cfd, buf, bufsize)) > 0) {
      ssize_t written = 0;
      while (written < nread) {
        ssize_t n = write(1, buf + written, (size_t)(nread - written));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) {
          perror("write");
          exit(1);
        }
        written += n;
      }
    }

    if (nread == -1) {
      perror("read");
      exit(1);
    }
    close(cfd);
  }
}
