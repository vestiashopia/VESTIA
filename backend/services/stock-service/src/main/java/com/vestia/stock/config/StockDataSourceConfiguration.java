package com.vestia.stock.config;

import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class StockDataSourceConfiguration {

    @Bean
    DataSource stockDataSource(@Value("${DATABASE_URL}") String databaseUrl) {
        URI uri;
        try {
            uri = URI.create(databaseUrl);
        } catch (IllegalArgumentException exception) {
            throw new IllegalStateException("DATABASE_URL must be a valid PostgreSQL connection URI.");
        }

        String rawUserInfo = uri.getRawUserInfo();
        int credentialSeparator = rawUserInfo == null ? -1 : rawUserInfo.indexOf(':');
        if (!"postgresql".equalsIgnoreCase(uri.getScheme())
                || uri.getHost() == null
                || uri.getRawPath() == null
                || uri.getRawPath().length() < 2
                || credentialSeparator < 1
                || credentialSeparator == rawUserInfo.length() - 1) {
            throw new IllegalStateException(
                    "DATABASE_URL must include a PostgreSQL host, database, username, and password.");
        }

        String jdbcUrl = "jdbc:postgresql://"
                + uri.getHost()
                + (uri.getPort() < 0 ? "" : ":" + uri.getPort())
                + uri.getRawPath()
                + (uri.getRawQuery() == null ? "" : "?" + uri.getRawQuery());
        HikariConfig config = new HikariConfig();
        config.setJdbcUrl(jdbcUrl);
        config.setUsername(decodeUriComponent(rawUserInfo.substring(0, credentialSeparator)));
        config.setPassword(decodeUriComponent(rawUserInfo.substring(credentialSeparator + 1)));
        config.setDriverClassName("org.postgresql.Driver");
        config.setPoolName("vestia-stock-postgres");
        config.setMaximumPoolSize(5);
        config.setConnectionTimeout(10_000);
        return new HikariDataSource(config);
    }

    private static String decodeUriComponent(String value) {
        return URLDecoder.decode(value.replace("+", "%2B"), StandardCharsets.UTF_8);
    }
}
