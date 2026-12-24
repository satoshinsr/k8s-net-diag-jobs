# Standard library only, so there is nothing to install.
FROM python:3.12-alpine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY netdiag ./netdiag
USER 10001:10001
ENTRYPOINT ["python", "-m", "netdiag"]
CMD ["/etc/net-diag/checks.json"]
