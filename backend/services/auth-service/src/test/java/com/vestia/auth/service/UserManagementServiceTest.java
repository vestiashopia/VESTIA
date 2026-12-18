package com.vestia.auth.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.BDDMockito.given;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;

import com.vestia.auth.dto.CreateUserRequest;
import com.vestia.auth.dto.RegisterRequest;
import com.vestia.auth.entity.RoleEntity;
import com.vestia.auth.entity.UserEntity;
import com.vestia.auth.repository.RoleRepository;
import com.vestia.auth.repository.UserRepository;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

class UserManagementServiceTest {

    private final UserRepository userRepository = mock(UserRepository.class);
    private final RoleRepository roleRepository = mock(RoleRepository.class);
    private final PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
    private final UserManagementService service =
            new UserManagementService(userRepository, roleRepository, passwordEncoder);

    @Test
    void createsUserWithNormalizedEmailHashedPasswordAndExistingRole() {
        RoleEntity customerRole = new RoleEntity("CUSTOMER", "Customer");
        given(userRepository.findByEmailIgnoreCase("client@example.com")).willReturn(Optional.empty());
        given(roleRepository.findAllByNameIgnoreCase("CUSTOMER")).willReturn(List.of(customerRole));
        given(passwordEncoder.encode("a-secure-password")).willReturn("bcrypt-hash");
        given(userRepository.save(any(UserEntity.class))).willAnswer(invocation -> invocation.getArgument(0));
        ArgumentCaptor<UserEntity> savedUser = ArgumentCaptor.forClass(UserEntity.class);

        var response = service.createUser(new CreateUserRequest(
                " CLIENT@EXAMPLE.COM ",
                "a-secure-password",
                Set.of("customer")));

        verify(userRepository).save(savedUser.capture());
        assertEquals("client@example.com", response.email());
        assertEquals(List.of("CUSTOMER"), response.roles());
        assertEquals("bcrypt-hash", savedUser.getValue().getPasswordHash());
        assertEquals(Set.of(customerRole), savedUser.getValue().getRoles());
    }

    @Test
    void refusesToAssignARoleThatDoesNotExist() {
        given(userRepository.findByEmailIgnoreCase("client@example.com")).willReturn(Optional.empty());
        given(roleRepository.findAllByNameIgnoreCase("CUSTOMER")).willReturn(List.of());

        assertThrows(ResponseStatusException.class, () -> service.createUser(new CreateUserRequest(
                "client@example.com",
                "a-secure-password",
                Set.of("CUSTOMER"))));

        verify(userRepository, never()).save(any(UserEntity.class));
        verify(passwordEncoder, never()).encode(any(CharSequence.class));
    }

    @Test
    void selfRegistrationAlwaysAssignsCustomerRole() {
        RoleEntity customerRole = new RoleEntity("CUSTOMER", "Customer");
        given(userRepository.findByEmailIgnoreCase("client@example.com")).willReturn(Optional.empty());
        given(roleRepository.findAllByNameIgnoreCase("CUSTOMER")).willReturn(List.of(customerRole));
        given(passwordEncoder.encode("a-secure-password")).willReturn("bcrypt-hash");
        given(userRepository.save(any(UserEntity.class))).willAnswer(invocation -> invocation.getArgument(0));
        ArgumentCaptor<UserEntity> savedUser = ArgumentCaptor.forClass(UserEntity.class);

        var response = service.registerCustomer(
                new RegisterRequest("client@example.com", "a-secure-password"));

        verify(userRepository).save(savedUser.capture());
        assertEquals(List.of("CUSTOMER"), response.roles());
        assertEquals(Set.of(customerRole), savedUser.getValue().getRoles());
        assertEquals("bcrypt-hash", savedUser.getValue().getPasswordHash());
    }
}
